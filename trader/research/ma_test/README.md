# MA stratejileri geri testi: çalıştırma ve varsayımlar

## Dosyalar

| Dosya | İçerik |
|---|---|
| `indir.py` | Veriyi indirir (Binance vision, Yahoo chart API). Çıktı `data/` (commit edilmez). |
| `strateji.py` | Göstergeler ve 28 sinyal tanımı: 20 giriş (G1–G19, G11a/G11b ayrı), 6 filtre (F1–F6), 2 çıkış (E1–E2). |
| `motor.py` | Bar döngülü geri test motoru, al-ve-tut, metrikler. |
| `calistir.py` | Tüm kombinasyonları iç/dış örneklemde çalıştırır; `sonuc.csv`, `al_ve_tut.csv`, `SONUC.md` üretir. |
| `test_motor.py` | Birim testleri (geleceğe bakmama önek testi, giriş/çıkış fiyatı, stop, maliyet). |
| `SONUC.md` | Sonuç tabloları ve özet. |

Çalıştırma:

```
python3 indir.py          # veri (bir kez)
python3 -m unittest -v test_motor
python3 calistir.py       # SONUC.md, sonuc.csv
```

## Sayım notu

Görev metninde giriş stratejisi sayısı 19 yazıyor, ama liste MA kapanış kırılımının HMA(40) ve SMA5+RSI(5) varyantlarını ayrı saydığında 20 madde ediyor. İkisi de test edildi: toplam 20 giriş + 6 filtre + 2 çıkış = 28 varyant, 7 seride ve 2 dönemde. "Hızlı/yavaş MA çaprazı" referans olarak G1'dir; filtreler ve çıkışlar bu üzerine kuruludur.

## Periyot seçimi (en sık geçen, `kart_fikirleri.json` sayımı)

- Çapraz çifti: EMA 20/50 (kartlarda en sık çift; tekil EMA sıklığı 200 (18) > 50 (15) > 20 (9)).
- Fiyat-SMA: SMA 20 (kartta açık).
- Rejim: EMA 200. Geri çekilme: EMA 50 (G7) ve EMA 20 (G6, G8).
- Diğer periyotlar kartta açık yazılan değerlerdir (HMA 40, SMA 5 + %0,1 eşik + RSI 5, EMA 5 zarf, %1 bant, KAMA 10/2/30, Bollinger 20/2, RSI 14, MACD 12/26/9, ATR 14).
- Hiçbir periyot optimize edilmedi.

## Kartta olmayan kurallar (varsayım, sonuçları etkiler)

Bu kurallar kartta yazmıyor; en makul yorum seçildi ve kodda `NOT` ile işaretlendi:

- **Trend tanımı** (G6, G7, G8, geri çekilme ailesi): G6'da EMA20 eğimi, G7'de EMA50 > EMA200, G8'de EMA20 eğimi + mum onayı (yutan veya çekiç/kayan yıldız).
- **RSI teyidi** G5'te (RSI 50 ve MA yönü) uygulanmadı; yalnız RSI-EMA21(RSI) çaprazı.
- **Hacim**: G2'de hacim onayı kullanılmadı; yalnız RSI 50 ve MACD histogram işareti. Yahoo endeks hacmi güvenilir değil.
- **Pivot** (G10): 5 barlık yerel tepe/dipler, 2 bar sonra onaylı.
- **Sıkışma** (G9): Bollinger bant genişliği son 100 barın %20 diliminde, son 5 bar içinde; kırılım = bant dışına kapanış.
- **Tükenme** (G13): son 10 barda EMA10'dan ≥2 ATR uzaklaşma; sonra EMA20 kırılımı ters yön.
- **Sahte kırılım** (G12): EMA20 kırılımı 1–2 bar içinde geri alınırsa ters yön.
- **BBMA sadeleştirme** (G16): MA5/MA10 zarfı tam uygulanmadı; yön = SMA5 vs SMA10, tetik = SMA20 kırılımı.
- **MA'dan sapma** (G17): ≥2 ATR sapma ve momentum dönüşü (kapanış önceki kapanışa göre).
- **Bant dışı → içi** (G18): Bollinger(20,2).
- **Filtre F4**: EMA50 ile EMA100 arası bant. **F5**: EMA50 5 bar eğimi. **F6**: sermaye eğrisi SMA(10); aktiflik koşulu `eşit veya üstü` (pozisyon yokken düz eğri aktif sayılır; `>` kullanıldığında hiç işlem olmuyordu, düzeltildi).
- **E2 iz süren çıkış**: SMA(10) (kartta 10 SMA açıkça geçiyor). E1: ters çaprazda düz çıkış (yeni ters pozisyon yok).
- **Pip**: kartlardaki pip eşiği (G11b, 10 pip) %0,1'e çevrildi.

## Motor kuralları

- Ters sinyal çıkışı: giriş sinyalleri olaydır; karşıt yönde olay geldiğinde pozisyon kapanır ve (flip modunda, filtre izin veriyorsa) karşı yöne açılır. Bu, "ters sinyalde çıkış" kuralıdır.
- Filtreler yalnız girişi engeller; ters olay gelirse mevcut pozisyon yine kapanır.
- Stop: giriş ∓ 2 ATR(14). Stop fiyatı sinyal barındaki ATR ile belirlenir. Bar içinde düşük/yüksek stopa değerse stopta, açılış stopun ötesindeyse açılışta dolar.
- Maliyet taraf başına: kripto 0,07%, XAU/Brent/SPX 0,03% (fiyata eklenir; giriş ve çıkışta).
- Dönem sonu: açık pozisyon son kapanıştan kapatılır.
- İç örneklem ve dış örneklem ayrı simülasyonlar; her biri flat başlar. Göstergeler tüm geçmişle ısınır (2019 verisi), bu geleceğe bakma değildir.

## Veri

- BTC/USDT, ETH/USDT: Binance `data-api.binance.vision`, 1d ve 4h, UTC mumları.
- XAUUSD: Yahoo `GC=F` (vadeli altın; kontrat geçişleri sürekli seri olarak birleştirilmemiştir, Yahoo'nun ham serisi kullanılmıştır).
- Brent: `BZ=F` (vadeli). SPX500: `^GSPC`. Yalnız 1d.
- Veri indirme tarihi: `data/indir_log.json` içinde. Veri commit edilmedi.

## Sınırlar

- 28 varyant × 7 seri = 196 kombinasyon. Çoklu test düzeltmesi yapılmadı; dış örneklemde 1,2 PF eşiğini geçen bazı kombinasyonlar şansla da olabilir.
- Maks. düşüş, bar kapanışlı mark-to-market eşdeğeridir; bar içi tepe-dip kayıpları yansımaz.
- Kaldıraç, fonlama, vade kaydırma (roll) maliyeti, vergi ve likidite modellenmedi.
- Hacim filtreleri kullanılmadı (G2 ve kartlardaki hacim teyitleri).

## S001–S100 (periyotlu_100.json) varsayımları

Bu bölüm `s100.py` için geçerlidir. Periyotlar kartta yazdığı gibi kullanılır; aşağıdakiler kartta sayısal olmayan kısımların yaklaşımlarıdır. Her stratejinin hangi yaklaşımla koşulduğu `SONUC_100.md` içindeki "Uygulama notu" sütununda yazar.

- **MA türü:** SMA/EMA ayrımı yok sayıldı (`ETIKET_KODLARI.md`); tüm MA'lar EMA.
- **Periyot "?":** kartta yok. Hızlı MA için 20, yavaş MA için 50, uzun MA için 200 kullanıldı.
- **Aylık periyot (10AY):** 10 × 21 = 210 işlem günü (S092).
- **Tetik ailesi:** KS = iki MA kesişimi; FK = fiyat MA kesişimi; GC = MA'ya geri çekilme + boğa/ayı kapanış; KR = MA kırılımı (PIVOT tokenı varsa pivot kırılımı); ZB = EMA(High/Low) zarf kırılımı veya BB bant kırılımı; OD = ±2 SD bant dönüşü (ATR tokenı varsa 2 ATR sapma); DZ = MA dizilimi oluşumu; SK = bant genişliği %20 sıkışma + SMA20 kırılımı (N = ilk periyot, yoksa 20); OS = osilatör eşik geçişi (RSI2 10/90, stokastik 20/80, MACD 0, CCI ±100, %R, %B, RSI(14) 30/70 varsayılan); MUM = yutan mum / pin bar / inside bar / terk edilmiş bebek (1d gap yaklaşımı).
- **OS ve MUM kapıları:** periyot varsa, long yalnız fiyat son periyot MA'sının üstündeyse, short tersi.
- **Ek koşul tokenları:** HHHL (MA1>MA2), EGIM (5 bar MA eğimi), HTF (fiyat EMA200 tarafı; 4s'de de 200 bar, yani üst zaman dilimi değil), FTARAF (fiyat son MA tarafı, kart açık değil), RSI(14)>50, STO (K<80 long / K>20 short), MACD histogram işareti, CCI işareti, ADX>20, ATR genişlemesi, BB orta bant tarafı, HA rengi, DZ hizalaması.
- **Uygulanmayan tokenlar:** hacim (CMF, HAC) ve kartta sayısal olmayan bağlamlar (REJIM, ENDEKS, SAAT, SAPMA, UZATMA, BIRIKIM, TEPKI, FIB, IKIBACAK, TUKENME, ZARF1 vb.) uygulanmadı; her biri `SONUC_100.md` notlarında ayrıca yazar.
- **Çıkış kodları:** TS, KS, SH, Y = ters sinyal (flip) + 2 ATR stop. SH'nin kartta sayısal stop/hedefi yok, ortak kural kullanıldı. FK ve IZ = fiyat MA(P0) karşı tarafa geçince çık. OR = SMA20'ye dönüşte çık. OS = RSI(14) 70/30'da çık (varsayım). EGIM = MA(P0) eğim dönüşünde çık.
- **Test edilemeyenler (7):** S053 (ORB), S058 (gap eşiği kartta yok), S063 (VIX verisi yok), S072 ve S089 (dakikalık gap/VWAP), S088 (UTC saat penceresi sayısal değil), S098 (kural yok).
- **Veri ve süre:** 1m/5m/15m kartlar 1d/4s verisinde koşuldu; zaman dilimi uyumsuzluğu notu `SONUC_100.md`'dedir.
