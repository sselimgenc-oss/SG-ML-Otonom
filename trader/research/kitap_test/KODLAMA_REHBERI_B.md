# B kartları kodlama rehberi

`from ortak_b import *` (ortak.py dahil gelir). Tanımlar: `tanimlar.md`. Kartta sayı varsa kartın sayısı, yoksa V.
Yön: +1 boğa, −1 ayı. Bool/yön Series doğrudan `long_giris` / `short_giris` olur. Fiyat kolonu NaN ise karşılaştırma False verir.
Pivot kullanan her şey `pivot_n` bar gecikmelidir; `shift(-k)`, `center=True`, `bfill` yazma.

| Kart ifadesi | Çağrı |
|---|---|
| swing tepe/dip, son tepe, önceki dip | `son_pivotlar(df)` → `tepe1, tepe2, dip1, dip2` (+`_i`) |
| yükselen tepe-dip, trend yapısı, HH/HL | `swing_yapisi(df)` |
| salınım dizisi, bacak, dalga | `zigzag(df)` → `p1..p6, i1..i6, yon` |
| destek, direnç, yatay seviye, kilit seviye | `destek_direnc_seviyeleri(df)` → `destek, direnc`; güçlü: `*_dokunus >= 3` |
| seviyeye yakın, bölgeye dokunur, tepki | `seviyeye_yakin(df, seviye)`, `bolgede(df, alt, ust)` |
| trend çizgisi | `trend_cizgisi(df)` → `alt` (yükselen, `alt_egim>0`), `ust` (düşen, `ust_egim<0`) |
| trend çizgisi kırılımı | `kirilim(df, tc.alt, -1, tc.alt_egim)` / `kirilim(df, tc.ust, 1, tc.ust_egim)` |
| kanal, paralel, kanal ortası | `kanal(df)` → `alt, ust, orta, yon` |
| çatal, medyan çizgi | `catal(df)` |
| Fibonacci geri çekilme, %38.2/%50/%61.8 | `fib_seviyeleri(df)` → `g382, g500, g618…`; `fib_bolgesinde(df, .382, .618)` |
| Fibonacci uzantı / hedef | `fib_seviyeleri(df)` → `u1272, u1618` |
| OTE, premium/discount | `fib_bolgesinde(df, *V["ote"])`; `fib_seviyeleri(df).oran > 0.5` |
| fan çizgisi, hız çizgisi | `fib_fan(df)` |
| kırılım (seviye, direnç, destek) | `kirilim(df, seviye, yon)`; seviye yoksa en yakın S/R |
| N bar zirve kırılımı | ortak: `df.close > donchian(df, n)[0]` |
| hacimli kırılım | `kirilim(...) & hacim_teyidi(df)` |
| sahte kırılım, tuzak, başarısız kırılım | `sahte_kirilim(df, seviye, yon)` (yon=+1 → ayı sinyali) |
| yeniden test, retest, rol değişimi | `retest(df, seviye, yon)` |
| yapı kırılımı, BOS, CHoCH, MSS | `yapi_kirilimi(df)` → `bos, choch, yon`; kısa: `bos(df)`, `choch(df)` |
| likidite süpürme/avı, stop avı, 2B | `likidite_supurme(df)` |
| eşit tepeler/dipler, likidite havuzu | `esit_tepe_dip(df)` |
| 1-2-3 dönüşü | `donus_123(df)` |
| order block, emir bloğu | `order_block(df)` → `boga_alt, boga_ust, ayi_alt, ayi_ust`; giriş: `bolgede(df, ob.boga_alt, ob.boga_ust)` |
| breaker, mitigation | `order_block` + karşı yön `retest` |
| arz/talep bölgesi, baz | `arz_talep_bolgesi(df)` (boga = talep, ayi = arz) |
| FVG, dengesizlik, imbalance | `fvg(df)` |
| boşluk, gap | `bosluk(df)` |
| itki/dürtü/momentum mumu, sert hareket | `itki_mumu(df)` |
| pin bar, uzun fitil, fitil reddi | `pin_bar(df)`; ortak: `cekic`, `kayan_yildiz` |
| range, konsolidasyon, yatay bant, kutu, dikdörtgen | `range_tespit(df)` → `aktif, ust, alt, orta` |
| range kenarı, bant sınırı | `range_kenari(df)` (+1 alt kenar) |
| range/kutu kırılımı | `r.aktif & (df.close > r.ust)` |
| sıkışma, daralma, squeeze | `sikisma(df)`; dar bar: ortak `nr(df, 7)` |
| güçlü trend, trend gücü | `guclu_trend(df)` |
| rejim, boğa/ayı piyasası, ana trend | `rejim(df)` |
| geri çekilme, pullback, düzeltme | `geri_cekilme(df)` veya `fib_bolgesinde(df)` |
| birikim, dağıtım, spring, upthrust | `birikim(df)` → `birikim, dagitim, spring, upthrust` |
| bayrak, flama | `bayrak(df)` → `yon, direk` |
| üçgen (simetrik/yükselen/alçalan) | `ucgen(df)` → tip kolonları, `kirilim`, `yukseklik` |
| kama | `kama(df)` → `yukselen, dusen, kirilim` |
| çift tepe / çift dip / üçlü | `cift_tepe(df)`, `cift_dip(df)`, `adet=3` → `sinyal, boyun, hedef` |
| baş-omuz, ters baş-omuz, boyun çizgisi | `bas_omuz(df)`, `ters_bas_omuz(df)` → `sinyal, boyun, hedef` |
| kulplu fincan | `fincan_kulp(df)` → `sinyal, pivot, hedef` |
| yuvarlak dip, çanak | `yuvarlak_dip(df)` |
| uyumsuzluk, divergence (RSI/MACD), gizli | `divergence(df, "rsi" \| "macd" \| seri)` → `boga, ayi, gizli_boga, gizli_ayi` |
| harmonik, Gartley, yarasa, kelebek, yengeç, AB=CD | `harmonik(df)` |
| Elliott, 5 dalga, 3. dalga | `elliott(df)` → `itki5, dalga3` |
| ölçülen hareket, formasyon hedefi | formasyonun `hedef` kolonu; `olculen_hedef(seviye, yukseklik, yon)` |
| yuvarlak sayı, psikolojik seviye | `yuvarlak_sayi(df)` |
| önceki gün/hafta yüksek-düşük, pivot noktası (P, R1, S1) | `onceki_seviyeler(df, "D" \| "W" \| "M")` |
| seans, Asya/Londra aralığı, açılış aralığı | `seans_araligi(df, bas, bit)` (yalnız gün içi veri) |
| POC, değer alanı, hacim profili | `hacim_profili(df)` → `poc, vah, val` |
| üst zaman dilimi, HTF trend/seviye | `htf_uygula(df, "D", fonk)` |
| PLdot | `pldot(df)` |

Notlar
- Motor hedefi yalnız sabit ATR katı (`hedef_atr`) olarak alır. Formasyonun `hedef` kolonu fiyat seviyesidir: `long_cikis = df.high >= hedef.ffill(limit=V["formasyon_bekleme"])` gibi çıkış koşuluna çevir; tüm seriden istatistik çıkarıp sabit kata çevirme (ileriye bakış olur).
- Formasyon `sinyal` kolonları boyun/pivot kırılımıdır; "formasyon oluşunca gir" diyen kart da bunu kullanır (kırılmadan formasyon tamam sayılmaz).
- Kodlanamaz (kartı atla, nedenini yaz): tam Elliott sayımı, Gann açıları, emir defteri/gerçek likidite, haber, korelasyon, tanımı kitaba bırakılmış kavramlar. Ayrıntı: `tanimlar.md` son bölüm.
- Yeni fonksiyon eklersen `python test_ortak_b.py` geçmeli (ileriye bakmama).
