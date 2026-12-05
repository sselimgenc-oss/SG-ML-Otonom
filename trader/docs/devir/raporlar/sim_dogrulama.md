# Çevrimdışı simülatör doğrulaması: gerçek kâğıt işlemleri ile karşılaştırma

Tarih: 2026-11-29 (defter kopyası 29.11 10:30'a kadar). Yalnızca okuma/ölçüm yapıldı; depo kodu, `sim.py` ve defter DEĞİŞTİRİLMEDİ, commit/push yok.

## Özet (5 satır) ve karar

1. Giriş tarafı güvenilir: 20 işlemin 20'si taramada aynı barda, aynı yönde, aynı giriş referansıyla çıkıyor; dolum (açılış + 2 bp), ücret (%0,05) ve stop/hedef tetik fiyatları gerçekle bire bir tutuyor.
2. Sim "olduğu gibi" gerçeği tutturmuyor: 10 karşılaştırılabilir kapalı işlemde ort. |ΔR| = 0,324, işaretli ort. ΔR (sim − gerçek) = −0,157; 2 işlemde (IN1-RSI2@4h) sim hiç çıkış üretmiyor.
3. Nedenler üç yapısal eksik: (1) kural çıkışı (EXIT_RULE) simde yok, (2) 27.11 stop tabanı simde yok, (3) simde 1R = |dolum−stop|, motorda 1R = |planlanan giriş−stop| + ~%0,2 maliyet payı (sim-R büyüklüğü ort. 1,17 kat şişik).
4. Bu üçü düzeltilince (tekrar oynatmada) 12 kapalı işlemde ort. |ΔR| = 0,010, işaretli ort. ΔR = +0,005: kalan fark bar içi zamanlama, mark-fiyat ve TradFi kayma modeli gibi küçük kalemler.
5. n çok küçük: 20 işlem, 12 kapalı (11'i kripto, 1'i TradFi), 8 açık; trail, rejim-flip, zaman-stopu ve basa-baş yolları gerçek örnekle hiç sınanmadı.

**KARAR: Simülatörde hata var (c türü), yeri aşağıda: kural çıkışı yok, stop tabanı yok, R birimi farklı.** Çekirdek (giriş/dolum/stop/hedef/ücret) doğru; sapma tek bir sabit "X R" yanlılığı değil, işaretli bir karışım: kural çıkışlı işlemlerde sim çok kötümser (−1,36 R'ye kadar), kazananlarda R büyüklüğü şişik (+0,23…+0,35 R), kaybedenlerde fazla negatif (−0,07…−0,42 R). Mevcut çevrimdışı testlerin (HTF, 50 coin, çıkış açık/kapalı) mutlak R/beklenti değerleri bu nedenle yanlı; varyantlar arası göreli sıralama büyük ölçüde korunur ama garanti değildir (aşağıda "Etki").

## 1. Yöntem ve veri

- Gerçek defter: `veri/ledger.sqlite` (read-only). `trade_entries` 20, `trade_exits` 12 (8 açık; `equity_marks` son satırda n_open=8, tutarlı). Parametre sürümü tek: varsayılan SignalParams (= `arm_harness.BASE_PARAMS`).
- Mum verisi: `fapi.binance.com` bu ortamdan erişilebilir değil (451, bölge kısıtı). Bunun yerine data.binance.vision günlük USDT-M dosyaları (1m/15m/1h/4h, 14 sembol, 26-28.11) indirildi: `sim_dogrulama/yeni_veri/`; mark-price 1m: `yeni_mark/`; mevcut `htf_test/veri` ile birleşik kümeler: `birlesik_veri/` (yalnız vadeli, 28.11 23:59'a kadar) ve `birlesik_spot/` (+ 29.11 için kripto spot 1m/15m/1h/4h, perp-spot bazı (BTC 4,7 bp, ETH 4,8, SOL 5,3, XRP 5,3, TRX 8,4 bp) çıkarılarak).
- **Veri sınırı (d):** 29.11 için TradFi (hisse/BZ) verisi YOK (vision dosyası henüz yayınlanmadı); kripto için spot vekil. TradFi açık işlemleri yalnız 28.11 23:59'a kadar kontrol edilebildi.
- Simülatör: `cikis_olcum/sim.py::sim1` (varyant A, BE+kısmi+iz+rejim+zaman). Tarama: `trader_ml.ml1.scan.scan_pair_tf` (`after=25.11 12:00`). Aynı kodla tekrar oynatma için sim1 kaynağı çalışma anında yamalanarak (dosya değişmeden) çıkış nedeni/fiyatı izlendi; "düzeltilmiş" varyant = gerçek (tabanlı) stop + kural çıkışı eklentisi (`scan.rule_exit_close_ms`) + motorun R tanımı. Betikler: `sim_dogrulama/betik/`.
- Canlı yol paritesi: taramanın `prefix_recompute` (canlı yol eşdeğeri) ile örneklem karşılaştırması: 55/55 aday aynı (tarama nedensel, ileri bakış yok).

## 2. Giriş kontrolü (adım 2): 20/20 eşleşme

Sinyal barı, yön ve giriş referansı (karar mumu kapanışı) 20 işlemde de taramayla aynı. Hedef 15/16 birebir aynı (4 hedefsiz = iz süren kip, NaN); #21'de hedef %0,02 farklı (29.11 spot vekil veri). Dolum: gerçek giriş = sonraki bar açılışı − kayma; kripto ort. 2,0-2,8 bp (sim 2 bp, tick yuvarlaması dışında bire bir), hisse/BZ 4,0-4,4 bp (6 işlem; sim 2 bp: `cost_overrides` simde yok, (b)). Stop: 16/20 aynı; 4/20 farklı (#6, #10, #17, #18) ve hepsinde gerçek stop DAHA GENİŞ; nedeni 27.11 00:41'de eklenen **stop tabanı** (`src/trader_engine/stop_tabani.py`, `gates.py:349`). Taban fonksiyonunu tarama adaylarına uyguladım: 4 genişletmenin dördü fiyatına kadar aynı çıktı (ör. #6: taban %1,000 giriş = 613,917; #10: BZ c_rt=%0,24 → %1,2).

| # | Enstruman TF Kurulum Yon | Sinyal bari kapanisi | Gercek giris (zaman / fiyat) | Sim giris fiyati | Gercek kayma bp (sim 2) | Stop gercek | Stop sim-tarama | Hedef | Giris/Sinyal eslesmesi |
|---|---|---|---|---|---|---|---|---|---|
| 1 | SOL 4h IN1-RSI2 short | 11-26 20:00 | 11-26 20:00 / 71.23 | 71.2357 | +2.8 | 74.6804 | 74.6804 | 64.3892 | ayni bar/yon/giris; stop AYNI |
| 2 | ETH 1h IN1-RSI2 short | 11-26 21:00 | 11-26 21:00 / 1703.51 | 1703.52 | +2.1 | 1731.29 | 1731.29 | 1649 | ayni bar/yon/giris; stop AYNI |
| 4 | BTC 1h T1-GERI3 short | 11-26 23:00 | 11-26 23:00 / 60511.2 | 60511.3 | +2.0 | 60979 | 60979 | - | ayni bar/yon/giris; stop AYNI |
| 3 | TRX 1h T1 short | 11-26 23:00 | 11-26 23:00 / 0.30391 | 0.303919 | +2.3 | 0.305142 | 0.305142 | - | ayni bar/yon/giris; stop AYNI |
| 5 | XRP 4h T1 short | 11-27 00:00 | 11-27 00:00 / 0.9433 | 0.943311 | +2.1 | 0.969879 | 0.969879 | - | ayni bar/yon/giris; stop AYNI |
| 6 | BTC 1h PA2-ONCEKI short | 11-27 05:00 | 11-27 05:00 / 61379.3 | 61379.3 | +2.0 | 62005.6 | 61858.6 | 60740.4 | ayni bar/yon/giris; stop FARKLI (taban) |
| 7 | ETH 1h IN1-RSIDONUS short | 11-27 07:00 | 11-27 07:00 / 1733.28 | 1733.28 | +2.0 | 1754.74 | 1754.74 | 1691.38 | ayni bar/yon/giris; stop AYNI |
| 8 | TRX 4h IN1-RSI2 short | 11-27 08:00 | 11-27 08:00 / 0.30528 | 0.305289 | +2.3 | 0.30948 | 0.30948 | 0.297089 | ayni bar/yon/giris; stop AYNI |
| 9 | XRP 1h MF1-PINBAR short | 11-27 09:00 | 11-27 09:00 / 0.9757 | 0.975705 | +2.0 | 0.9869 | 0.9869 | 0.9539 | ayni bar/yon/giris; stop AYNI |
| 15 | BTC 1h GF1-UCLU short | 11-27 15:00 | 11-27 15:00 / 59166.1 | 59166.2 | +2.0 | 62206.9 | 62206.9 | 58508.7 | ayni bar/yon/giris; stop AYNI |
| 10 | BZ 1h IN1-RSI2 long | 11-27 15:00 | 11-27 15:00 / 91.25 | 91.2282 | +4.4 | 90.1155 | 90.1762 | 93.2777 | ayni bar/yon/giris; stop FARKLI (taban) |
| 13 | GOOGL 1h GF1-UCLU short | 11-27 15:00 | 11-27 15:00 / 272.17 | 272.226 | +4.0 | 282.76 | 282.76 | 267.98 | ayni bar/yon/giris; stop AYNI |
| 11 | MSFT 1h GF1-UCLU short | 11-27 15:00 | 11-27 15:00 / 490.76 | 490.862 | +4.1 | 502.78 | 502.78 | 483.72 | ayni bar/yon/giris; stop AYNI |
| 12 | NVDA 1h MF1-ICCUBUK short | 11-27 15:00 | 11-27 15:00 / 146.5 | 146.531 | +4.1 | 156.12 | 156.12 | 127.44 | ayni bar/yon/giris; stop AYNI |
| 16 | META 4h PA2-FVG long | 11-27 16:00 | 11-27 16:00 / 635.72 | 635.587 | +4.1 | 612.09 | 612.09 | 682.29 | ayni bar/yon/giris; stop AYNI |
| 17 | BZ 1h MF1-ICCUBUK long | 11-27 20:00 | 11-27 20:00 / 90.84 | 90.8182 | +4.4 | 89.7005 | 89.96 | 92.45 | ayni bar/yon/giris; stop FARKLI (taban) |
| 18 | SOL 1h MF1-YUTAN short | 11-28 03:00 | 11-28 03:00 / 71.65 | 71.6557 | +2.8 | 72.3867 | 72.25 | 70.51 | ayni bar/yon/giris; stop FARKLI (taban) |
| 19 | ETH 1h TF1 short | 11-28 11:00 | 11-28 11:00 / 1645.52 | 1645.52 | +2.0 | 1664.65 | 1664.65 | - | ayni bar/yon/giris; stop AYNI |
| 20 | SOL 1h GF1-UCLU short | 11-28 11:00 | 11-28 11:00 / 70.69 | 70.6959 | +2.8 | 73.9 | 73.9 | 67.66 | ayni bar/yon/giris; stop AYNI |
| 21 | BTC 1h GF1-TREND short | 11-29 09:00 | 11-29 09:00 / 58686.2 | 58689.4 | +2.5 | 62206.9 | 62206.9 | 51680.2 | ayni bar/yon/giris; stop AYNI |

(Sim giriş fiyatı = bar açılışı ± 2 bp; "gerçek kayma bp" = işlem yönünde aleyhe kayma, sim varsayımı 2 bp. #3 ve #4'te stop fark yok çünkü bu işlemler taban devreye girmeden (27.11 00:41'den önce) açıldı; #5 de öncesi, tabanı zaten geçiyordu.)

## 3. Çıkış kontrolü (adım 3) ve R farkı (adım 4)

Tanımlar: "Sim-aynen" = sim1 olduğu gibi (taramanın stopu, kural çıkışı yok, kendi R tanımı). "Düzeltilmiş sim" = gerçek giriş/stop + kural çıkışı + R'nin motor tanımıyla ifadesi (R_gerçek = net PnL / planned_risk; planned_risk = qty × (|planlanan giriş − stop| + ~%0,201 × giriş)). Gerçek R funding içerir (ort. etkisi +0,002 R, aralık −0,006…+0,010); simde funding yok.

| # | Enstruman | Gercek cikis (zaman, neden, fiyat) | Gercek R | Sim-aynen (cikis, neden, R) | dR aynen | Duzeltilmis sim (cikis, neden, fiyat, R gercek birimde) | dR duz. | Zaman | Fark sinifi |
|---|---|---|---|---|---|---|---|---|---|
| 1 | SOL 4h IN1-RSI2 | 11-28 00:00 other 71.64 | -0.130 | kapanmadi (acik) | - | 11-28 00:00 rule 71.6343 -0.131 | -0.001 | ayni bar | (c) kural cikisi yok |
| 2 | ETH 1h IN1-RSI2 | 11-26 23:00 other 1693.47 | +0.270 | 11-27 02:00 stop -1.093 | -1.363 | 11-26 23:00 rule 1693.47 +0.271 | +0.000 | ayni bar | (c) kural cikisi yok; (c) R birimi |
| 4 | BTC 1h T1-GERI3 | 11-27 02:07 stop 61009.5 | -0.959 | 11-27 02:00 stop -1.195 | -0.237 | 11-27 02:00 stop 61009.5 -0.969 | -0.010 | ayni bar | (c) R birimi; (a) bar ici zaman |
| 3 | TRX 1h T1 | 11-27 03:08 stop 0.3053 | -0.959 | 11-27 02:00 stop -1.374 | -0.415 | 11-27 02:00 stop 0.305294 -0.949 | +0.010 | FARKLI bar | (c) R birimi; (d) mark-fiyat tetigi (+66 dk) |
| 5 | XRP 4h T1 | 11-27 05:52 stop 0.9703 | -0.985 | 11-27 04:00 stop -1.054 | -0.070 | 11-27 04:00 stop 0.970364 -0.987 | -0.002 | ayni bar | (c) R birimi; (a) |
| 6 | BTC 1h PA2-ONCEKI | 11-27 08:17 stop 62036.7 | -0.971 | 11-27 05:00 stop -1.193 | -0.222 | 11-27 08:00 stop 62036.6 -0.975 | -0.004 | ayni bar | (c) stop tabani yok (sim stopu dar: 1. barda vurdu); (c) R birimi |
| 7 | ETH 1h IN1-RSIDONUS | 11-27 14:38 target 1691.72 | +1.624 | 11-27 14:00 target +1.857 | +0.233 | 11-27 14:00 target 1691.72 +1.619 | -0.005 | ayni bar | (c) R birimi; (a) |
| 8 | TRX 4h IN1-RSI2 | 11-27 16:00 other 0.30113 | +0.804 | kapanmadi (acik) | - | 11-27 16:00 rule 0.30112 +0.815 | +0.010 | ayni bar | (c) kural cikisi yok |
| 9 | XRP 1h MF1-PINBAR | 11-27 14:34 target 0.9541 | +1.592 | 11-27 14:00 target +1.844 | +0.253 | 11-27 14:00 target 0.954091 +1.593 | +0.001 | ayni bar | (c) R birimi; (a) |
| 15 | BTC 1h GF1-UCLU | 11-29 08:22 target 58520.6 | +0.192 | 11-29 08:00 target +0.193 | +0.001 | 11-29 08:00 target 58520.4 +0.186 | -0.006 | ayni bar | (a); (d) 29.11 spot vekil veri |
| 10 | BZ 1h IN1-RSI2 | 11-27 16:36 stop 90.02 | -1.035 | 11-27 16:00 stop -1.129 | -0.094 | 11-27 16:00 stop 90.0704 -0.979 | +0.057 | ayni bar | (c) stop tabani; (b) TradFi stop kaymasi 10,6 bp (sim 5); (c) R birimi |
| 13 | GOOGL 1h GF1-UCLU | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 11 | MSFT 1h GF1-UCLU | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 12 | NVDA 1h MF1-ICCUBUK | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 16 | META 4h PA2-FVG | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 17 | BZ 1h MF1-ICCUBUK | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 18 | SOL 1h MF1-YUTAN | 11-28 10:50 target 70.53 | +1.222 | 11-28 10:00 target +1.570 | +0.348 | 11-28 10:00 target 70.5241 +1.232 | +0.010 | ayni bar | (c) stop tabani; (c) R birimi; (a) |
| 19 | ETH 1h TF1 | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 20 | SOL 1h GF1-UCLU | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |
| 21 | BTC 1h GF1-TREND | ACIK | - | acik | - | acik (cikis uretmedi) | - | - | tutarli (sim de kapatmadi) |

Zaman sütunu: sim çıkış barı ile gerçek dakikalık çıkışın barı. Dakika düzeyinde (1m son-fiyat): stop/hedef çıkışlarının 8'inde (#15 hariç) 6'sı gerçek dakikayla birebir, #3 mark-fiyatla (son-fiyatla 02:41, mark 03:08 = gerçek), #10 gerçekten 1 dk önce (16:36 / veri 16:37). Çıkış FİYATI düzeltilmiş simde gerçekle 0-0,7 bp içinde (TradFi #10: +5,6 bp, gerçek stop kayması 10,6 bp).

### İstatistik (sim − gerçek, R cinsinden; n küçük)

| Aşama | n | ort. abs ΔR | işaretli ort. ΔR | medyan ΔR |
|---|---|---|---|---|
| V0 sim aynen (kendi stop, sim-R, kural çıkışı yok) | 10* | 0,324 | −0,157 | −0,082 |
| V1 + gerçek (tabanlı) stop | 10* | 0,306 | −0,163 | −0,078 |
| V2 + R birimi motor tanımında | 10* | 0,136 | −0,120 | −0,003 |
| V3 + kural çıkışı | 12 | 0,010 | +0,005 | −0,000 |
| V3 funding'siz gerçeğe karşı | 12 | 0,007 | +0,007 | |

*#1 ve #8'de sim çıkış üretmiyor (kural çıkışı yok → sim pozisyonu 48 mum zaman stopuna kadar açık tutuyor), bu yüzden V0-V2'de n=10. Toplam R (12 işlem): gerçek +0,667; V3 +0,727. 10 ortak işlemde gerçek −0,007, V0 −1,573 (farkın çoğu tek işlem: #2, −1,36 R).

### Hata/Fark sınıflandırması

**(c) Mantık hataları / eksikler (önemli bulgular)**

1. **Kural çıkışı (EXIT_RULE) simde yok.** Motor: `position_manager.py::evaluate_exit` (satır 82; hedef kipi dalında `if ctx.rule_exit`, satır 99), `strategy_runner.py::_rule_exit` (satır ~511); 15 dk BE/kısmi: `engine.py::_modes_step` (2023), `_maybe_partial` (2126); tarama tarafında `scan.rule_exit_close_ms` var ama `cikis_olcum/sim.py::sim1` hiç kullanmıyor (hedef-kipi bloğu satır 53-58: yalnız stop, hedef, zaman). Etki: gerçek kapalı 12 işlemin 3'ü (#1, #2, #8; hepsi IN1-RSI2) kural çıkışıyla (neden `other`) kapandı. Sim #2'de stopa gidip −1,09 R veriyor (gerçek +0,27: 1,36 R fark), #1 ve #8'de sim işlemi açık sayıyor. Kapsam: son 2,7 günde taramadaki adayların %57'si EXIT_RULE'lu kurulumlardan (IN1 ailesi %61), yani sistematik; yön: kötümser olduğu işlemde (#2) ama kural çıkışı kârlı kapatabildiği için işaret garantili değil (V3'te üç işlemde +0,27/−0,13/+0,80 gerçekleşti).
2. **Stop tabanı (27.11) simde yok.** `cikis_olcum/sim.py` satır 128-135 (taramadan gelen `stop` doğrudan kullanılıyor). Motor `gates.py:349 stop_tabani_uygula` / `stop_tabani.py:uygula`: stop mesafesi < taban (= max(0,5 ATR, c_rt/0,2 × giriş)) ise genişletir (≥0,7 taban), daha darsa `stop_width`, genişletme sonrası rr<rr_min ise `rr_below_min` ile eler. Etki: 27.11 01:00 sonrası eşleşen adaylarda %28 elenir (132 stop_width + 4 rr_below_min / 493) ve ~%20'si genişletilir; yani sim, botun reddettiği adayların dörtte birini işler ve kalanların beşte birini daha dar stopla işler. Gerçek örnek: #6'da sim stopu 05:00 barında (giriş barı) vuruyor, gerçek 3 saat sonra; #10, #18, #17 aynı sebeple farklı stop. Tek tek R etkisi küçük (V0→V1: |ΔR| 0,324→0,306) ama aday seçimi etkisi büyük. Taban fonksiyonunu tarama adaylarına yeniden uyguladım: 132/132 stop_width ve 4/4 rr_below_min bot kararıyla birebir (8 uyuşmazlık hepsi 27.11 01:00'de, hisse; başka bir kapı önce davranmış).
3. **R birimi farkı.** `sim.py` satır 28 (`risk=sgn*(fill-stop)`) ve satır 44-46 (`fin`). Motor 1R = qty×(|planlanan giriş − stop| + %0,2×giriş) (ledger `planned_risk`); sim 1R = qty×|dolum − stop|. Sonuç: sim-R büyüklüğü gerçeğin 1,04-1,45 katı (ort. 1,17). Kazanan işlemlerde +0,23…+0,35 R şişirme, stop çıkışlarında −1,05…−1,37 yerine gerçek −0,95…−0,99. Bu tek başına |ΔR|'yi 0,306'dan 0,136'ya indiriyor (V1→V2). Dar stoplu (ör. TRX %0,38 stop: 1,45 kat) kurulumlar daha çok şişiyor.

**(b) Ücret/kayma modeli**
- Ücret: gerçek = %0,05 × notional (giriş/çıkış), sim FEE=0,0005: eşleşiyor. Funding simde yok: ort. +0,002 R, ihmal edilebilir (n=12).
- Kripto dolum kayması: giriş 2 bp, hedef 2 bp, stop 5 bp: gerçekle eşleşiyor (BTC #4: stop fiyatı 61009,5 vs sim 61009,49).
- TradFi/emtia: `cost_overrides` (giriş 4, stop 10 bp "open"; 6/15 "closed"; 8/20 "weekend") simde yok; sim 2/2/5 bp. Gözlenen: giriş 4,0-4,4 bp (6 işlem), stop çıkışı #10 BZ'de 10,6 bp → #10'da +0,057 R fark. TradFi kapalı işlem n=1; yön: sim iyimser.
- Kısmi kâr (PT) dolum fiyatı: sim kısmı tetik seviyesinde (+1,5R) doldurur; motor 15 dk adımında piyasa emriyle doldurur (`engine.py::_modes_step`, `_maybe_partial`, target_mode=resting). Tek gözlem (#19 ETH): `equity_marks.wallet` 08:45'te +4,0156 sıçradı (kısmi bacak, ledger'da ayrı çıkış satırı yok); qty 0,224'te bu tutar yaklaşık 1626,8 fiyatına (+1,0R seviyesi) karşılık geliyor (ETH 08:22'de 1,89R'ye kadar indi, sonra 1626'ya döndü); sim +1,5R (1616,3) varsayıyor → bu işlemde sim kısmi bacak için ≈0,26 R iyimser. Bu bir çıkarımdır (fiyat cüzdan deltasından geri hesaplandı); n=1.

**(a) Bar içi / bar-kapanış zamanlaması:** Sim çıkışı bar açılışına yazıyor, gerçek dakikada vuruyor (örn. 02:07 vs 02:00); fiyat ve R aynı. 12 işlemde 11'i aynı barda. BE/PT: motorda 15 dk adımı, sim barda. Kapalı işlemlerde `A` ile `A_noBEPT` aynı sonucu verdi (BE/PT sonucu değiştirmedi), yani bu örnekte test edilemedi.

**(d) Veri farkı:** (i) #3 TRX: motor tetiği mark fiyatla (cost.trigger_source=mark); son-fiyat mumu 02:41'de stopu 0,3 tick aştı, mark 03:08'de; sim 66 dk erken çıktı, R farkı yalnız +0,010. (ii) 29.11 kripto için spot vekil (#15 R farkı −0,006). (iii) TradFi 29.11 verisi yok.

## 4. Açık işlemler (8)

Gerçekte açık: #11 MSFT, #12 NVDA, #13 GOOGL, #16 META, #17 BZ, #19 ETH, #20 SOL, #21 BTC. Düzeltilmiş ve ham sim hiçbirini kapatmıyor (TradFi 28.11 23:59'a, kripto 29.11 10:47'ye kadar): tutarlı. Ek not: #19 ETH TF1 simde +1,89R'ye çıkmış (BE+PT tetiklenmiş), gerçekte de kısmi bacak alınmış görünüyor (yukarıda). Zaman stopu (48 bar) henüz hiçbirinde dolmadı: yol test edilemedi.

## 5. Ters kontrol (adım 5): simin ürettiği, botun işlemediği sinyaller

Pencere: 26.11 18:00 → 29.11 10:00 (TradFi 29.11 00:00'a kadar). Tarama 968 aday, pencere içi `decision_events` 1034 satır (toplam 1118). Birleştirme anahtarı (çift, tf, kurulum, yön, karar mumu):

| Sonuç | Adet | Açıklama |
|---|---|---|
| Girildi (gerçek işlem) | 20 | (+1 `order_failed` TSLA GF1-RETEST) |
| arm_conflict | 215 | aynı çift/barda daha öncelikli kol kazandı (sim her kolu ayrı işler) |
| stop_width + rr_below_min (stop tabanı) | 132 + 4 | tabanda elendi (simde taban yok) |
| session_closed | 101 | hisse/emtia seans kapısı (simde yok) |
| risk_denied | 61 | risk/küme/pozisyon sınırları |
| etiket_rejim | 49 | etiket kuralı (rejim) |
| ml_filter | 2 | ML kapısı; `ml_score` her yerde boş: ML1 henüz model üretmedi, kapı fiilen devre dışı |
| **Defterde hiç satırı olmayan sim sinyali** | **383** | 348'i çifte açık pozisyon varken, 28'i pozisyonun çıkış mumunda (aynı-bar yeniden giriş yasağı), **7 açıklanamayan** |

Açıklanamayan 7: AAPL 5 (27.11 16:00-18:00, hisse seansı/Şükran sonrası kısa gün), kripto 2 (29.11 08:00 XRP, 10:00 TRX; vekil spot barlar). Ayrıca 449 "yalnız bot" satırı var (bunların 436'sı stop_width): tarama, kütüphane adaylarını `MIN_STOP_ORAN` = %0,6 altında atıyor (`scan.py` satır 236, yalnız çevrimdışı ML1 taraması içindir); %94'ünün stop oranı bunun altında. Bu zararsız: taban en az %1'in %70'i = %0,7 stop ister, yani bu adaylar zaten botta elenir. Geri kalan 4 satır (arm_conflict/risk_denied) tabanla genişletilebilir daraltılmış adaylar; ihmal edilebilir.

Sim "olduğu gibi" aynı pencerede (kurulum×çift×tf başına tek açık pozisyon, `serialize` mantığı) 676 işlem açıyor (298'i hâlâ açık) mevcut 20'ye karşı; bunların yalnız 15'i gerçek girişle örtüşüyor. Yani çevrimdışı testlerin işlem kümesi, botun gerçekte işlediği kümenin ~30-35 katı; bot "bir çiftte tek pozisyon, öncelikli kol, seans/risk kapıları" ile çok daha seçici. Çevrimdışı beklenti, botun seçilmiş alt kümesine otomatik uygulanamaz.

## 6. Etki ve öneri

- Mutlak R beklentileri: sim-R ort. ×1,17 şişik (işaret korunur). Varyant karşılaştırmaları (HTF, çıkışlar açık/kapalı) aynı birim hatasını paylaştığı için sıralama büyük ölçüde korunur, ama stop mesafesi farklı olan varyantlar (ör. dar stoplu kurulumlar) orantısız şişer.
- IN1 ailesi (adayların %61'i) ve tüm EXIT_RULE'lu kurulumlar için sim çıkışı eksik: bu kolların çevrimdışı sonuçları güvenilmez.
- 27.11 öncesi verilerle yapılan testlerde taban yoktu zaten; ama botun şu anki davranışını (taban) temsil etmek için taban + kural çıkışı + R tanımı eklenmeli. Eklenti kodu (`betik/duz.py`: `sim_rule` yaması, `floor_apply`) doğrulama amaçlı; depoya yazılmadı.
- `htf_test/kos.py` ve `coin50/kos.py` `arm_harness.simulate` kullanıyor (BE/PT bile yok); kural çıkışı, taban ve R birimi eksikleri orada da geçerli (kodu inceleyerek; bu iki koşu ledger'a karşı ayrıca çalıştırılmadı).

## 7. Sınırlar

n=20 giriş / 12 çıkış; kapalı olanların 11'i kripto, 1'i BZ, 0 hisse. Kural çıkışı yalnız IN1-RSI2 ile, BE/PT/iz süren stop/rejim-flip/zaman stopu gerçek bir örnekle doğrulanmadı (kapalı işlemlerde tetiklenmedi). Dosya dışı varsayım: ETH #19 kısmi bacak çıkarımı cüzdan deltasına dayanır. TradFi 29.11 ve tüm 29.11 kripto için doğrudan vadeli verisi yok.

## Dosyalar

- Bu rapor: `scratchpad/sim_dogrulama/rapor.md`
- Betikler: `.../sim_dogrulama/betik/` (indir.py, birlestir.py, tarama.py, giris_kontrol.py, duz.py, ana.py, istatistik.py, ters.py, taban_dogrula.py, paritet*.py, dakika.py, sim_islemleri.py)
- Ham çıktılar: `son_tablo.pkl`, `duz_birlesik_spot.pkl`, `ters_aday2.pkl`, `sim_islemleri.pkl`; veri: `yeni_veri/`, `yeni_mark/`, `birlesik_veri/`, `birlesik_spot/`.
