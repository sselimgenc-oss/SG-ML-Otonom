# sim_v2: düzeltilmiş simülatörle üç çevrimdışı testin yeniden koşusu

Tarih: 2026-11-29. Yalnızca çevrimdışı ölçüm: depo kodu, eski `sim.py`, eski test klasörleri ve defter DEĞİŞTİRİLMEDİ; commit/push yok. Tüm koşular `nice -n 19`, 3 süreç, örnekleme YOK (tam koşu).

## Özet (5 satır)

1. sim_v2 kapıyı geçti: gerçek 12 kapalı işlemde ort. |ΔR| = **0,0055** (eşik 0,03; en büyük tek fark 0,010); işaretli ort. +0,001. Üç eksik (kural çıkışı, stop tabanı, motor R birimi) ve TradFi `cost_overrides` kapatıldı.
2. **Çıkışlar: sonuç aynı.** Bot çıkışı − sabit 2R = −0,001 R (GA −0,010 … +0,008); BE tek başına hafif zararlı (−0,006), kısmi kâr hafif yararlı (+0,006), kural çıkışı eklemek/çıkarmak fark yaratmıyor (−0,002). Sistem hâlâ eksi beklentili (A: −0,066 R; eski −0,094).
3. **15m ve HTF: sonuç aynı ama fark küçüldü.** 15m hâlâ 1h'den kötü (−0,095 vs −0,077; GA'lar ayrık) ama aradaki fark 0,067'den 0,018 R'ye indi. HTF filtresi en iyi +0,011 R (1h) ile 0,10 R eşiğinin çok altında, filtreli sonuç hâlâ negatif.
4. **50 coin: kısmen değişti.** Genel hüküm (geniş kenar yok) aynı, ama 45 coin 4s+1g beklentisi −0,038 → **−0,016** ve GA artık sıfırı kapsıyor (−0,035 … +0,004). "Düşük sıra daha kötü" gradyanı zayıfladı: 1–10 −0,004, 11–25 −0,020, 26–50 −0,018 (hepsi sıfırı kapsıyor, aralarında anlamlı fark yok). Hisse/emtia hâlâ en kötü (−0,105, GA tamamen negatif).
5. 14 enstrüman için TF kırılımı (1h −0,077, 4s −0,041, 1g +0,012; kripto-5'te 1h −0,072 [GA −0,085 … −0,059], 4s −0,021, 1g +0,039): 1h tek anlamlı biçimde eksi dilim; "1h'yi bırak?" sorusu için işaret güçlü ama bu sim ML kapısı/çakışma/risk sınırları olmadan.

## Test başına tek satır

| Test | Eski sonuç | Yeni sonuç (sim_v2) | Karar |
|---|---|---|---|
| C1 Çıkışlar açık/kapalı | 2R'den fark yok | A−B2 = −0,001 (−0,010 … +0,008); kural çıkışı ablasyonu −0,002 (−0,007 … +0,002) | **AYNI** |
| C2 15m vs 1h; HTF filtresi | 15m 1h'den kötü; HTF fark yaratmıyor | 15m −0,095 vs 1h −0,077 (hâlâ kötü, fark daralmış); HTF en çok +0,011 | **AYNI** (15m farkı ve filtre etkisi küçüldü) |
| C3 50 coin | düşük sıra kötü, hisse en kötü | 45 coin −0,016 (GA sıfırı kapsıyor); 11–25 ≈ 26–50; hisse/emtia −0,105 | hisse **AYNI**; "düşük sıra kötü" **KISMEN DEĞİŞTİ** (zayıfladı, anlamsız) |

## 1. sim_v2'de ne düzeltildi (`sim_v2/sim_v2.py`; `cikis_olcum/sim.py` kopyalanıp genişletildi)

| Eksik | Motor kaynağı | sim_v2'de nasıl |
|---|---|---|
| Kural çıkışı (EXIT_RULE) | `position_manager.py:99` (`if ctx.rule_exit`), `strategy_runner._rule_exit` | Kural dizisi motorun kendi fonksiyonundan: `trader_ml.ml1.scan.rule_exit_close_ms` (EXIT_RULE fn'i çalıştırır). Sırası motorla aynı: stop → hedef → kural → zaman stopu; kapanışta doğruysa sonraki mum açılışında piyasadan çıkış. Yalnız hedef-kipi kollar (13 IN1 kurulumu). |
| Stop tabanı (27.11 00:41Z) | `gates.py:349`, `stop_tabani.py::uygula` | Her aday doğrudan `ST.uygula` (aynı cfg `engine.paper.json`, aynı `rt_maliyet`, `rr_min_of`, `max_atr_of`) ile geçer; elenen aday (stop_width / rr_below_min) girilmez ve pozisyon kilitlemez, genişletilenin stopu yenilenir. Tüm geçmişe uygulanır (`floor_from` parametresiyle yalnız 27.11 00:41Z sonrasına da çevrilebilir). |
| R birimi | `risk.py::loss_at_stop`, ledger `planned_risk` | 1R = \|planlanan giriş − stop\| + 0,001 × (planlanan giriş + stop) (= ledger planned_risk/qty; ≈ +%0,2 maliyet payı). Planlanan giriş = sinyal mumu kapanışı. BE/kısmi/iz tetikleri motordaki gibi dolum-stop mesafesiyle kalır. |
| TradFi maliyeti | `cost_overrides` (engine.paper.json) | Seans etiketi (open/closed/weekend; `AT.session_tag`'in vektörlü eşi, 12.000 örnekte 0 uyuşmazlık) → giriş/çıkış/stop kayması; stop tabanı c_rt'si de aynı etiketle. |

Ek ayrıntı: geçersiz dolum (stop yanlış tarafta) artık girişi atlıyor, eski sim'deki gibi sonraki tüm girişleri kilitlemiyor. Ücret R'si (`fee_r`) birim değişimiyle yeniden hesaplandı.

## 2. Kapı (B): gerçek işlemlerle mutabakat

Defter `sim_dogrulama/veri/ledger.sqlite`, mumlar `sim_dogrulama/birlesik_spot`, adaylar `aday_birlesik_spot.pkl` (tarama çıktısı). Betik: `sim_v2/recon.py`; tam tablolar `sim_v2/recon_tablo.md`. Sim'e GERÇEK stop verilmedi: stop tabanı sim_v2'nin kendisi uyguluyor.

**Birincil (botun o anki davranışı: taban yalnız 27.11 00:41Z sonrası kararlara):** 12 kapalı işlem, **ort. |ΔR| = 0,0055**, işaretli ort. +0,0009, medyan −0,0005, en büyük |ΔR| 0,0102. Gerçekte açık 8 işlemin 8'i sim'de de açık. Sim'in kendi hesapladığı 12 stopun 12'si gerçek stopla aynı (3'ü tabanla genişletilen: #6, #10, #18). **KAPI GEÇTİ (≤ 0,03).**

| # | Enstrüman TF Kurulum | Yön | Taban | Gerçek çıkış (neden) | Sim çıkış | Gerçek R | Sim R | ΔR |
|---|---|---|---|---|---|---|---|---|
| 1 | SOL 4h IN1-RSI2 | short | - | 11-28 00:00 (other) | 11-28 00:00 | −0,130 | −0,131 | −0,001 |
| 2 | ETH 1h IN1-RSI2 | short | - | 11-26 23:00 (other) | 11-26 23:00 | +0,270 | +0,271 | +0,000 |
| 3 | TRX 1h T1 | short | - | 11-27 03:08 (stop) | 11-27 02:00 | −0,959 | −0,949 | +0,010 |
| 4 | BTC 1h T1-GERI3 | short | - | 11-27 02:07 (stop) | 11-27 02:00 | −0,959 | −0,969 | −0,010 |
| 5 | XRP 4h T1 | short | - | 11-27 05:52 (stop) | 11-27 04:00 | −0,985 | −0,987 | −0,002 |
| 6 | BTC 1h PA2-ONCEKI | short | genişletildi | 11-27 08:17 (stop) | 11-27 08:00 | −0,971 | −0,975 | −0,004 |
| 7 | ETH 1h IN1-RSIDONUS | short | - | 11-27 14:38 (target) | 11-27 14:00 | +1,624 | +1,619 | −0,005 |
| 8 | TRX 4h IN1-RSI2 | short | - | 11-27 16:00 (other) | 11-27 16:00 | +0,804 | +0,815 | +0,010 |
| 9 | XRP 1h MF1-PINBAR | short | - | 11-27 14:34 (target) | 11-27 14:00 | +1,592 | +1,593 | +0,001 |
| 10 | BZ 1h IN1-RSI2 | long | genişletildi | 11-27 16:36 (stop) | 11-27 16:00 | −1,035 | −1,028 | +0,007 |
| 15 | BTC 1h GF1-UCLU | short | - | 11-29 08:22 (target) | 11-29 08:00 | +0,192 | +0,186 | −0,006 |
| 18 | SOL 1h MF1-YUTAN | short | genişletildi | 11-28 10:50 (target) | 11-28 10:00 | +1,222 | +1,232 | +0,010 |

(Gerçek R funding içerir; funding'siz gerçeğe karşı ort. |ΔR| = 0,0033. Sim çıkış saati bar açılışı, gerçek dakikalık; R ve fiyat aynı.)

**İkincil (sim_v2 varsayılanı, taban TÜM geçmişe):** 11 işlem (TRX #3, taban öncesi açıldığı için tabanda `stop_width` ile elendi), ort. |ΔR| = 0,0057, en büyük 0,0166 (#4 BTC: taban öncesi açılmış işlemin stopu sim'de genişletildi: tasarım gereği fark, hata değil).

Önceki doğrulamadaki V3 (gerçek stop elle verilerek) 0,010 idi; şimdi stop tabanı da sim içinden geldiği hâlde 0,0055. Kalan farklar: bar içi zamanlama, mark-fiyat tetiği (#3), TradFi stop kayması (#10), kısmi dolum fiyatı.

## 3. C1: Çıkışlar açık/kapalı (`sim_v2/c1/`)

Tasarım aynı: 14 sembol × 1s/4s/1g, 55 kurulum, kesim 2026-11-26 20:00Z, giriş tarihi ≥ 2024-01-01, maliyet 5 bp ücret + kayma, haftalık küme bootstrap (1000, seed 7), aynı girişlerde eşli karşılaştırma. Farklar: stop tabanı girişleri eler (aday elenme oranı 1s %16,6, 4s %7,4, 1g %4,6), R birimi motor tanımında. n: 167.664 (eski 163.635; kural çıkışı pozisyonu kısalttığı için girişler çoğaldı, taban azalttı).

| Varyant | Eski ort. R (GA) | Yeni ort. R (GA) | Eski A−varyant (GA) | Yeni A−varyant (GA) |
|---|---|---|---|---|
| A bot çıkışı | −0,094 (−0,110 … −0,078) | −0,066 (−0,078 … −0,054) | - | - |
| A_15m (BE 15 dk) | −0,100 | −0,069 | - | - |
| B 1.5R | −0,104 | −0,072 | +0,010 (+0,004 … +0,016) | +0,006 (−0,001 … +0,013) |
| B 2R | −0,095 | −0,065 | +0,001 (−0,006 … +0,007) | −0,001 (−0,010 … +0,008) |
| B 3R | −0,078 | −0,052 | −0,016 (−0,032 … −0,000) | −0,014 (−0,032 … +0,006) |
| A − BE | −0,083 | −0,061 | −0,011 (−0,015 … −0,007) | −0,006 (−0,009 … −0,003) |
| A − kısmi | −0,104 | −0,073 | +0,010 (+0,006 … +0,014) | +0,006 (+0,003 … +0,009) |
| A − (BE+kısmi) | −0,095 | −0,067 | +0,001 | +0,001 (−0,005 … +0,007) |
| A − iz stop | −0,089 | −0,063 | −0,005 | −0,003 (−0,013 … +0,003) |
| A − rejim çıkışı | −0,094 | −0,066 | −0,000 | −0,000 |
| A − zaman stopu | −0,092 | −0,066 | −0,002 | −0,001 (−0,002 … +0,001) |
| **A − kural çıkışı (YENİ)** | yoktu | −0,064 | - | −0,002 (−0,007 … +0,002) |

15 dk ince taramalı BE: A_15m−B2 = −0,004 (−0,013 … +0,006) (eski −0,005). Kırılımlar (A−B2, yeni): 1s −0,002, 4s −0,005, 1g +0,033 (−0,008 … +0,076), kripto −0,004, hisse +0,011, emtia +0,019; hiçbirinde GA sıfırı dışlamıyor. Kural çıkışı yalnız 4s'te anlamlı küçük zarar: A−noRule = −0,011 (−0,021 … −0,002); diğer dilimlerde sıfır. IN1 kollarında (%60 işlem) A −0,066, A_noRule −0,062, B2 −0,066.

**Karar: aynı.** Bot çıkışı sabit 2R'den ayırt edilemiyor; BE hafif zararlı, kısmi hafif yararlı, birbirini götürüyor; kural çıkışı değer eklemiyor. Tek değişim: eski "A−1.5R = +0,010 (anlamlı)" artık anlamsız (+0,006). Mutlak R eksi seviyesi daralmış (−0,094 → −0,066) çünkü R birimi büyüdü (+%0,2 maliyet payı + genişleyen stoplar) ve dar stoplu kötü girişler elendi; bu ÇIKIŞ kurallarından gelen bir iyileşme değildir.

## 4. C2: HTF filtresi ve 15m vs 1h (`sim_v2/c2/`)

Tasarım aynı: 15m/1h/4s/1g, 14 sembol, 54 kurulum, filtre tanımı aynı (4s EMA50, 1g EMA20, 1h EMA50, hafta EMA10; 15m için 1h+4s EMA50 varsayımı), filtre girişten önce uygulanır, çıkış tarihi ≥ 2024-01-01, iid bootstrap (2000, seed 1). Fark: simülatör sim_v2 (botun gerçek çıkış ayarı: BE+kısmi+iz+rejim+zaman+kural çıkışı, stop tabanı, motor R birimi, TradFi maliyeti). Kesim 2026-11-26 20:00Z (eski htf koşusu 11-27 00:00Z; 4 saatlik fark ihmal edilebilir). Taban elenme oranı: 15m %29,1, 1h %16,6, 4s %7,4, 1g %4,6 (15m'de en çok, çünkü stopları dar).

Tüm dönem (2024-01 … 2026-11), net beklenti R/işlem (GA):

| TF | Eski filtresiz | Yeni filtresiz | Eski filtreli | Yeni filtreli | Eski fark | Yeni fark (filtreli − filtresiz) |
|---|---|---|---|---|---|---|
| 15m | −0,176 (−0,181 … −0,171), n 247.540 | **−0,095** (−0,099 … −0,092), n 206.446 | −0,178 | −0,089 | −0,002 (−0,011 … +0,007) | +0,006 (+0,001 … +0,012) |
| 1h | −0,109 (−0,118 … −0,101), n 112.250 | **−0,077** (−0,082 … −0,072), n 115.650 | −0,092 | −0,066 | +0,017 (+0,003 … +0,032) | +0,011 (+0,003 … +0,020) |
| 4s | −0,045 (−0,062 … −0,028) | −0,041 (−0,050 … −0,032), n 44.253 | −0,026 | −0,033 | +0,019 (−0,008 … +0,044) | +0,008 (−0,006 … +0,021) |
| 1g | −0,007 (−0,045 … +0,031) | +0,012 (−0,010 … +0,032), n 8.572 | −0,042 | −0,000 | −0,035 (−0,098 … +0,023) | −0,012 (−0,044 … +0,020) |

Yürüme-ileri (2025-11 … 2026-11): filtresiz 15m −0,104, 1h −0,089, 4s −0,074, 1g +0,007; filtre farkı 15m −0,004 (−0,014 … +0,005), 1h +0,016 (+0,003 … +0,029), 4s +0,021 (+0,001 … +0,040), 1g −0,019 (−0,064 … +0,026). (Eski: 15m −0,021, 1h +0,021, 4s +0,044, 1g −0,056.)

Ücret payı: 15m 0,069 R/işlem (eski 0,121), 1h 0,057 (0,084), 4s 0,042 (0,057), 1g 0,021 (0,029); brüt (ücretsiz) beklenti 15m −0,027, 1h −0,019, 4s +0,001, 1g +0,033.

**Karar:**
- 15m: **aynı yönde**: 1h'den hâlâ kötü (GA'lar ayrık) ve brüt beklentisi de eksi; ancak fark 0,067 R'den 0,018 R'ye indi: eski farkın çoğu stop tabanı (dar stoplu 15m girişlerinin %29'unun elenmesi) ve R birimi kaynaklıydı. "15m kalıcı kapalı" kararı korunur ama gerekçe artık "çok kötü" değil "1h'den biraz kötü, net eksi".
- HTF filtresi: **aynı**: en iyi etki 1h +0,011 / yürüme-ileri 4s +0,021; 0,10 R eşiğinin çok altında, filtreli beklenti hâlâ negatif (1h −0,066, 4s −0,033), 1g'de filtre işe yaramıyor/zarar. Eski sonuçtaki 15m yürüme-ileri "filtre kötüleştiriyor" (−0,021) artık anlamsız (−0,004).

## 5. C3: 50 coin, 4s+1g ve TF kırılımı (`sim_v2/c3/`)

Tasarım aynı: `coin50/liste.csv` (hacme göre ilk 50, aynı liste), 1s/4s/1g, 55 kurulum, filtresiz, çıkış tarihi ≥ 2024-01-01, haftalık blok bootstrap (3000, seed 7). Coin verisi (data.binance.vision) yeniden indirildi (eski `coin50/veri` silinmişti; aynı kaynak/kapsam, kesim 2026-11-26 20:00Z). Hisse/emtia dilimi sim_v2 C2 (filtresiz) sonucu. Taban elenme oranı: 1s %4,5, 4s %3,5, 1g %5,5 (coinlerde stoplar daha geniş).

**4s+1g, net R/işlem (GA):**

| Dilim | Eski | Yeni |
|---|---|---|
| (a) 45 coin (5 hariç) | −0,038 (−0,067 … −0,008), n 291.854 | **−0,016** (−0,035 … +0,004), n 375.279 |
| (b) mevcut 5 | −0,012 (−0,056 … +0,031) | −0,011 (−0,036 … +0,012) |
| (c) hisse/emtia (9 enstrüman) | −0,118 (−0,158 … −0,079), n 11.017 | **−0,105** (−0,134 … −0,075), n 11.829 |
| 1–10 (5 dahil) | −0,009 (−0,042 … +0,028) | −0,004 (−0,025 … +0,019) |
| 11–25 | −0,040 (−0,069 … −0,009) | −0,020 (−0,039 … +0,001) |
| 26–50 | −0,043 (−0,072 … −0,013) | −0,018 (−0,037 … +0,003) |
| 1–10 (5 hariç) | −0,007 | +0,001 (−0,021 … +0,025) |
| 26–50 (5 hariç) | −0,045 | −0,018 (−0,038 … +0,004) |
| Yürüme-ileri 45 coin | −0,034 (−0,078 … +0,010) | −0,020 (−0,049 … +0,010) |
| 1s ayrı (45 coin) | −0,095 | −0,063 (−0,073 … −0,053) |

Coin dağılımı: pozitif toplam R'li coin 45'te 8 → **11** (50'de 9 → 12). En iyi 5 (WLD, ZEC, MOVR, FET, UNI) +818 R; bu 5 çıkınca 40 coin −0,020 (−0,039 … −0,000) (eski −0,045). En kötüler CRV, LTC, XMR (−530 … −620 R).

**14 mevcut enstrüman, TF kırılımı (filtresiz, sim_v2; "1h'yi bırak?" için):**

| TF | 14 enstrüman: eski | 14 enstrüman: yeni (GA) | Yalnız kripto-5: yeni | Yalnız hisse/emtia-9: yeni |
|---|---|---|---|---|
| 1h | −0,109 (n 112.250) | **−0,077** (−0,088 … −0,065), n 115.650 | −0,072 (−0,085 … −0,059) | −0,106 (−0,136 … −0,080) |
| 4s | −0,045 | −0,041 (−0,061 … −0,019), n 44.253 | −0,021 (−0,043 … +0,001) | −0,116 (−0,146 … −0,085) |
| 1g | −0,007 | +0,012 (−0,021 … +0,048), n 8.572 | +0,039 (−0,005 … +0,085) | −0,061 (−0,115 … −0,008) |
| 4s+1g | −0,039 | −0,032 (−0,052 … −0,012) | | |

(1h brüt beklenti −0,019, ücret+kayma payı 0,057 R/işlem; yani 1h'de ücret kenarı tamamen yiyor ve brüt de eksi.) C1 de aynı sıralamayı verir (A: 1h −0,079, 4s −0,046, 1g ≈ 0).

**Karar:**
- Hisse/emtia en kötü: **aynı** (−0,105, GA tamamen negatif, hem kripto-5'ten hem coin havuzundan belirgin kötü).
- "Düşük sıra daha kötü": **kısmen değişti.** Yön hâlâ doğru (1–10 en iyi, nokta tahmini en yüksek) ama 1–10 ile 26–50 farkı 0,043 → 0,014 R'ye indi, üç dilimin de GA'sı sıfırı kapsıyor, 11–25 ile 26–50 arasında fark yok (−0,020 / −0,018). Önceki "26–50 kesin kötü, ~10 coinde kal" çıkarımı artık veriyle desteklenmiyor; sadece "genişletme için kanıt yok" kalıyor. 1g'de ilk 10 (5 hariç) +0,069 (+0,026 … +0,114) ilginç ama çoklu karşılaştırma içinde; kanıt sayılmaz.
- Genel: "geniş kenar yok" aynı; havuz artık sıfırı kapsıyor (−0,016) yani "kesin negatif" iddiası da yok.

## 6. Eski ve yeni neden farklı (okuma notu)

Mutlak seviyelerin hepsi eskiye göre daha az negatif (ör. 1h −0,109 → −0,077; 15m −0,176 → −0,095). Bu, strateji iyileşmesi değil, ölçüm değişimi: (i) 1R artık %0,2 maliyet payı kadar büyük ve stop tabanı dar stopları genişletiyor, bu yüzden aynı TL kaybı daha az R eder; (ii) dar stoplu (en kötü, en maliyetli) girişlerin %4–29'u tabanda elendi; (iii) kural çıkışı pozisyon süresini değiştirdi. Göreli karşılaştırmalar (varyant–varyant, filtreli–filtresiz) aynı birimi paylaştığı için daha güvenilir; mutlak R'ler öncekilerle KIYASLANMAMALI.

## 7. Kalan sınırlar

- **ML kapısı modellenmedi** (ML1 henüz aktif değil, `ml_score` boş; kapı fiilen kapalı). ML1 devreye girerse giriş kümesi değişir.
- Bot "çifte tek pozisyon, öncelikli kol (`arm_conflict`), seans kapısı, risk/küme limitleri" ile çok daha seçici; bu simde kurulum×çift×TF başına tek pozisyon var, bu kapılar yok. Çevrimdışı beklenti botun seçilmiş alt kümesine otomatik uygulanamaz (sim_dogrulama §5: ~30 kat fazla işlem).
- Mutabakat n=12 (11 kripto + 1 BZ, 0 hisse); trail/rejim-flip/zaman-stopu/BE yolları gerçek örnekle hâlâ sınanmadı (kapalı işlemlerde tetiklenmedi). Kural çıkışı yalnız IN1-RSI2 ile doğrulandı. 4s'te kural çıkışı hafif zararlı çıkıyor ama bu gerçek veriyle teyitli değil.
- Kısmi kâr dolumu tetik fiyatında (+1,5R) kaymayla; motor 15 dk adımında piyasa emriyle dolduruyor (tek gözlemde sim ≈ 0,26 R iyimser). BE/kısmi bar düzeyinde (A_15m yalnız BE'yi 15 dk ile ince tarar); mark-fiyat tetiği (kripto) yok; funding yok (ort. etki ≈ +0,002 R).
- TradFi seans etiketi bar açılış zamanına göre (9:30 sınırı saat başı bar içinde kalıyorsa küçük sapma). TradFi stop kayması config değeri (10 bp); #10'da gözlenen 10,6 bp.
- Çakışan kurulumlar: 55 kurulum aynı barlarda sinyal veriyor; n büyük, bağımsız örnek çok daha az. C1'de haftalık küme, C3'te haftalık blok bootstrap bunu zamanda kısmen yakalıyor; kurulumlar arası bağımlılığı yakalamaz, GA'lar fazla dar olabilir (C2'de iid bootstrap: en dar).
- Eski koşuların kod kopyaları (`geri_test`, `coin50_kod`) artık yok; yeni koşular güncel `sifir/trader` taramasını kullandı: giriş seti sürüm farkından da etkilenmiş olabilir (n farklarının bir kısmı bundandır). Eski htf koşusunun kesimi 11-27 00:00Z idi, yeni 11-26 20:00Z.
- 55 kurulum bu geçmişin bir kısmında seçildi: sonuçlar iyimser yönde yanlı; yürüme-ileri dilimi ayrıca verildi.

## Dosyalar

- Simülatör: `scratchpad/sim_v2/sim_v2.py`
- Mutabakat: `.../sim_v2/recon.py`, `.../sim_v2/recon_tablo.md`, `recon_gercek.pkl`, `recon_tum.pkl`
- C1: `.../sim_v2/c1/` (`kos.py`, `analiz.py`, `islem.parquet`, `sonuc_yeni.csv`, `sonuc_eski.csv`, `fark_yeni.csv`, `fark_eski.csv`, `taban_sayac.csv`, `analiz.out`)
- C2: `.../sim_v2/c2/` (`kos.py`, `analiz.py`, `islemler.parquet`, `sonuc_*.csv`, `fark_*.csv`, `taban_sayac.csv`, `analiz.out`)
- C3: `.../sim_v2/c3/` (`kos.py`, `analiz.py`, `islemler.parquet`, `sonuc_*.csv`, `coin_bazli_*.csv`, `taban_sayac.csv`, `analiz.out`); veri: `.../sim_v2/coin50/veri/`
- Bu rapor: `scratchpad/sim_v2/rapor.md`
