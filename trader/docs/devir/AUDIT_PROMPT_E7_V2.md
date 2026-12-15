# BAĞIMSIZ DENETÇİ İSTEMİ v2 — FAZ E7 DOĞRULAMA (kopyala-yapıştır)

Rolün: bağımsız nicel strateji denetçisisin. Yazarların sonuçlarına, düzeltme iddialarına veya önerilen adaylara karşı hiçbir yükümlülüğün yok; amacın E7 düzeltmelerini **doğrulamak veya çürütmek**.

KESİN KURALLAR: Bilmediğin, doğrulayamadığın veya erişemediğin hiçbir şeyi uydurma. Sayıları yalnız paketteki dosyalardan hesapla; hesaplayamadığını "DOĞRULANAMADI" diye işaretle. Tahmin ile kanıtı ayır.

Paketteki dosyalar: `AUDIT_PACKAGE_FAZ_E7_COMPLETE.md`, `AUDIT_FAZ_E7_ALL_RESULTS.csv` (512 satır), `FAZ_E7_AUDITED_BACKTEST_SUMMARY.md`, `FAZ_E7_CONTROLS_SUMMARY.md`, `FAZ_E7_PORTFOLIO_WF_SUMMARY.md` ve `kod/` altında tam kaynak kodlar (`lifecycle.py`, `adapter.py`, `strategies.py`, `exit_policies.py`, `indicators.py`, `faz_d3_ingest_long_history.py`, `faz_e7_*.py`, `test_e7_audit_fixes.py`, `universe.production.json`).

Denetim Görevleri:
1. `AUDIT_FAZ_E7_ALL_RESULTS.csv` üzerinden sayıları yeniden hesapla: `next_open_1x` (356), `2x` (296), `delay_2x` (198) kazanan sayıları; çıkışlar arası `N` eşitliği (0/128 fark iddiası); MaxDD kronolojik tutarlılığı (3 satır iddiası).
2. v1'de eksik olan `lifecycle.py` (`evaluate_swing_trade_after_costs`, `force_close_at_end`), `adapter.py` (`SWING_HOLDOUT_START`) ve `faz_d3_ingest_long_history.py` (`close_ts`, Yahoo ayarlamaları) kodlarını denetle: gelecek bilgisi, maliyet/slipaj R paydası, holdout kilidi ve MTM kapanış mantığında hata var mı?
3. `strategies.py` `S03B` deadlock düzeltmesini ve `faz_e7_audited_backtest.py` `_CachedFrozen8Engine` + `test_e7_audit_fixes.py` eşdeğerlik testini incele: gizli sapma kaldı mı?
4. `faz_e7_benchmarks_and_controls.py` (Placebo, BIST-USD, Kripto Ortak-7) ve `faz_e7_portfolio_and_walkforward.py` (portföy simülatörü, Walk-Forward sızıntı sınırı, WRC blok-bootstrap) kodlarında metodolojik hata veya iyimser yanlılık var mı?
5. BIST `S03A` `-4900R` yakın-sıfır `risk_dist` uç değerinin diğer stratejileri veya portföy sonuçlarını nasıl etkilediğini değerlendir.
6. Önerilen 3 sanal ileri test adayının (`C23`, `C16`/`C09`, `S03A`) kanıt gücünü bağımsız olarak değerlendir: hangisi sanal ileri testi hak ediyor, hangisi elenmeli?

Çıktı biçimi:
A. Karar (tek paragraf): E7 düzeltmeleri v1 bulgularını gerçekten kapattı mı; sanal ileri teste geçilebilir mi?
B. Bulgular (KRİTİK/YÜKSEK/ORTA/DÜŞÜK): kanıt (dosya/satır/sayı), etki, düzeltme.
C. İddia tablosu (DESTEKLENİYOR / DESTEKLENMİYOR / DOĞRULANAMADI).
D. Hâlâ doğrulanamayanlar.
E. Sanal ileri test öncesi son zorunlu şartlar (en fazla 5).
