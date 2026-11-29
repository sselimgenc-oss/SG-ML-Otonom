# Çıkış kuralları değer katıyor mu? (bot çıkışı vs sabit stop+hedef)

## Özet (5 satır)
1. Sonuç: **fark tespit edilemiyor.** Botun çıkış kuralları (kısmi kâr + başabaş + iz süren stop + zaman stopu) sabit 2R braketten ayırt edilemiyor: A−B2 = +0.001 R (95% GA −0.006 ... +0.007); 15 dk ince taramalı BE ile −0.005 R (−0.011 ... +0.001).
2. Aynı girişlerde (163.635 işlem, 14 sembol, 1s/4s/1g, 2024-01 ... 2026-11-26 20:00Z) her varyant eksi: bot çıkışı −0.094 R, 1.5R −0.104, 2R −0.095, 3R −0.078. Sorun çıkışta değil girişte; çıkışlar bu zararı kurtarmıyor.
3. Tek tek kurallar: kısmi kâr +0.010 R yardım (GA +0.006 ... +0.014); başabaş −0.011 R zarar (−0.015 ... −0.006); ikisi birlikte sıfıra yakın. İz süren stop, rejim çıkışı ve zaman stopu ~0 (|fark| ≤ 0.005).
4. 3R bot çıkışından +0.016 R daha iyi (bot−3R: −0.016, GA −0.032 ... −0.000), 1.5R'den bot +0.010 R iyi; ikisi de küçük ve yön tutarsız, ekonomik anlamı yok.
5. Zaman dilimi ve sınıf kırılımında hiçbir yerde tutarlı, anlamlı bir A−B2 farkı yok (1g, hisse, emtia: GA sıfırı kapsıyor).

**Karar: ÇIKIŞLAR YARARLI DA ZARARLI DA DEĞİL (fark tespit edilemiyor). Başabaş kuralı tek başına hafif zararlı (-0.011 R), kısmi kâr hafif yararlı (+0.010 R); birbirini götürüyor.**

## Botun gerçek çıkış mantığı (koddan)
Kaynak: `trader_engine/position_manager.py`, `trader_core/exit_modes.py`, `trader_core/signals.py`; ayar: `config/engine.paper.json` (`exit_modes.default = {breakeven: true, partial: true}`, `target_mode: resting`).
- İlk stop: sinyalin stopu; 1R = |giriş − ilk stop|.
- Kol başına iki yol (`EXIT_MODE`): **target** (hedef + zaman stopu, kolun `TIME_STOP`'u, yoksa 48 mum) ve **trail** (iz süren stop + rejim çıkışı; zaman stopu YOK). Bu testteki girişlerin %88'i target, %12'si trail kollarından.
- İz süren stop: en iyi uç ≥ giriş+1R olunca stop = uç − 3×ATR, yalnız sıkılaşır; kapanış stopu geçerse piyasadan çıkış. Rejim ters dönerse (long için trend_down) çıkış.
- Başabaş (BE): en iyi uç ≥ +1R → stop girişe +15 bp.
- Kısmi: en iyi uç ≥ +1.5R → pozisyonun %50'si piyasada kapanır, kalan iz/BE ile sürer.
- Hepsi bu `exit_modes` ile ve tek kaynak fonksiyonlarla (`exit_modes.py` sabitleri) uygulandı.

## Yöntem
- Giriş seti: `ml1/scan.scan_pair_tf` (55 kol × 14 sembol × 1s/4s/1g), paper config'teki 14 sembol. Her kolda motor gibi sıralı (pozisyon varken yeni sinyal yok), A çıkışıyla seri hale getirilmiş; **aynı girişler** tüm varyantlarda ayrı ayrı oynatıldı (eşli karşılaştırma). Giriş: sonraki mum açılışı. ML kapısı, risk/küme limitleri, `stop_tabani` YOK (ham sinyal seti).
- Simülatör: `research/arm_harness.simulate`'in genişletilmişi (`sim.py`). BE ve kısmi kapalıyken harness ile birebir aynı sonuç (55 kolun hepsi, `valid.py`).
- Maliyet hepsi için aynı: taker 5 bp/bacak, kayma giriş 2 / çıkış 2 / stop 5 bp.
- Varyantlar: A (bot), A_15m (BE'yi 15 dk alt mumlarla değerlendir), A_pess (en kötü sıra: BE tetik mumunda geri dönüş = stop), A−BE, A−kısmi, A−ikisi, A−iz stop, A−rejim çıkışı, A−zaman stopu, B1.5/B2/B3 (yalnız ilk stop + sabit hedef, yönetim yok; en fazla 100 mum, sonra piyasadan).
- GA: haftalık küme bootstrap (1000 çekiliş); işlemler kollar/semboller arası çakışık olduğu için bağımsız varsayılmadı. Max DD: çıkış zamanına göre kümülatif R (kollar paralel çalıştığı için büyük sayılar; yalnızca varyantlar arası kıyas içindir).
- Tam çalıştırma yapıldı, örnekleme yok.

## Ana tablo (tüm işlemler, n = 163.635)
| Varyant | Ort. R | %95 GA | Kazanma | Max DD (R) | A'dan fark (A−varyant) |
|---|---|---|---|---|---|
| A bot çıkışı | −0.094 | −0.109 ... −0.080 | %42.2 | 15.531 | - |
| A_15m (BE 15 dk) | −0.100 | −0.117 ... −0.084 | %42.3 | 16.499 | - |
| B 1.5R | −0.104 | −0.117 ... −0.091 | %40.3 | 17.090 | +0.010 (+0.004 ... +0.016) |
| B 2R | −0.095 | −0.113 ... −0.078 | %34.6 | 15.711 | +0.001 (−0.006 ... +0.007) |
| B 3R | −0.078 | −0.104 ... −0.053 | %28.2 | 13.065 | −0.016 (−0.032 ... −0.000) |
| A − BE | −0.083 | −0.100 ... −0.067 | %42.1 | 13.758 | −0.011 (−0.015 ... −0.006) |
| A − kısmi | −0.104 | −0.121 ... −0.086 | %38.9 | 17.236 | +0.010 (+0.006 ... +0.014) |
| A − (BE+kısmi) | −0.095 | −0.115 ... −0.075 | %36.9 | 15.736 | +0.001 (−0.007 ... +0.008) |
| A − iz stop | −0.089 | −0.108 ... −0.067 | %42.1 | 14.641 | −0.005 (−0.018 ... +0.004) |
| A − rejim çıkışı | −0.094 | −0.109 ... −0.078 | %42.2 | 15.501 | −0.000 |
| A − zaman stopu | −0.092 | −0.108 ... −0.077 | %42.1 | 15.237 | −0.002 (−0.004 ... +0.000) |

Eşli fark, 15 dk BE ile (A_15m − B): B1.5 +0.004 (−0.002 ... +0.009), B2 −0.005 (−0.011 ... +0.001), B3 −0.022 (−0.038 ... −0.006). En kötü sıra varsayımı (A_pess) −0.212 R verir, bu gerçekçi olmayan alt sınırdır; gerçek değer A ile A_15m arasında (BE ince taramada zaten −0.006 R kötüleşiyor).

## Kırılımlar (A_15m − B2 / A − B2; ikisini de koydum)
| Grup | n | A ort. R | A−B2 | A_15m−B2 | A−B1.5 | A−B3 |
|---|---|---|---|---|---|---|
| 1s | 118.409 | −0.111 | −0.001 (−0.009 ... +0.006) | −0.006 (−0.013 ... +0.001) | +0.007 | −0.016 |
| 4s | 38.527 | −0.057 | +0.005 (−0.008 ... +0.018) | −0.004 (−0.018 ... +0.010) | +0.015 | −0.020 |
| 1g | 6.699 | −0.008 | +0.015 (−0.014 ... +0.042) | +0.003 (−0.027 ... +0.032) | +0.022 | −0.001 |
| Kripto | 127.355 | −0.081 | −0.001 (−0.010 ... +0.007) | −0.006 (−0.014 ... +0.002) | +0.010 | −0.020 |
| Hisse | 27.155 | −0.151 | +0.010 (−0.003 ... +0.025) | +0.001 (−0.013 ... +0.015) | +0.009 | +0.008 |
| Emtia | 9.125 | −0.107 | −0.001 (−0.032 ... +0.031) | −0.005 (−0.034 ... +0.025) | +0.007 | −0.029 |
| Yalnız trail kolları | 18.965 | −0.102 | +0.008 (−0.015 ... +0.034) | −0.001 (−0.024 ... +0.021) | +0.016 | −0.009 |
| Yalnız target kolları | 144.670 | −0.093 | −0.000 (−0.007 ... +0.007) | −0.006 (−0.012 ... +0.002) | +0.009 | −0.017 |

Not: trail kollarında kısmi kâr+BE çıkarılınca (A−BEPT) ortalama −0.073'e çıkıyor (A−A_noBEPT = −0.029, GA −0.074 ... +0.013): hafif bir "yönetim zarar veriyor" işareti var ama anlamlı değil. Sembol/TF bazında daha ince tablolar `sonuc.csv` ve `fark.csv`'de.

## Sınırlar / basitleştirmeler
- Girişler ham sinyal seti (ML kapısı, risk limitleri, stop tabanı yok); setin tamamı eksi beklentili (−0.09 R), yani çıkış kuralı hiçbir şekilde pozitif beklentiye çeviremiyor.
- BE/kısmi bar kapanışında (veya A_15m'de 15 dk alt mumlarla) değerlendirildi; motorun gerçek 15 dk kararı A_15m ile yakın ama aynı değil. Mum içi sıra bilinmiyor: stop hedeften önce sayıldı; A_pess aşırı kötümser sınırdır.
- Kısmi dolum tetik fiyatında (+1.5R) kayma ile; adet yuvarlama/minimum notional modellenmedi. Hedef dolumu taker ücreti + kayma ile (motorda "resting" limit olabilir; hepsi için aynı maliyet).
- Fonlama (funding) yok, iki taraf için de eşit varsayım; komisyon sembole göre değişmedi (stok cost_overrides kullanılmadı).
- B braketi: 100 mum üst sınır (ilk stop + sabit hedef, başka kural yok). Hedef R'si sinyal stopundan; engine'in `stop_tabani` genişletmesi yok.
- Çözülmemiş (veri sonu/boşluk) işlemler tüm varyantlardan çıkarıldı (%3 civarı, 168.759 → ham). Çakışan kollar nedeniyle etkin bağımsız örnek sayısı n'den çok küçük; GA bunu haftalık küme ile hesaba katıyor.
- Kapsam dışı: 2026-11-26 20:00Z sonrası veri kullanılmadı.

## Dosyalar
`sim.py` (simülatör+giriş seti), `valid.py` (harness ile birebir doğrulama), `analiz.py`, `islem_1d_4h_1h.parquet` (işlem düzeyi), `sonuc.csv`, `fark.csv`, `analiz.out`.
