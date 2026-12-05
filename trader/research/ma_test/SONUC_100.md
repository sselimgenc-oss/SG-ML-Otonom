# S001–S100 MA stratejileri: geri test sonuçları

Kaynak: `periyotlu_100.json` (periyotlar AYNEN), `ETIKET_KODLARI.md`. Veri, maliyet, iç (2020–2023) / dış (2024–veri sonu) ayrımı ve motor önceki testle aynı (`SONUC.md`). Üretim: `s100.py`.

Veri: BTC/ETH Binance 1d+4h; XAU GC=F, Brent BZ=F, SPX ^GSPC 1d. Kart 1m/5m/15m ise 1d/4s'de koşuldu. Maliyet: kripto 0,07%, diğerleri 0,03% taraf başına. Stop 2 ATR(14); çıkış kodu uygulaması aşağıda. Hiçbir parametre optimize edilmedi.

## Özet: dış örneklemde PF > 1,2 ve ≥30 işlem olan enstrüman sayısı

| No | Enstrüman sayısı | Enstrümanlar | Strateji |
|---|---|---|---|
| S057 | 5 | BTC/USDT, Brent, ETH/USDT, SPX500, XAUUSD | FK + - · T · çıkış TS · periyot 50 |
| S012 | 4 | BTC/USDT, ETH/USDT, SPX500, XAUUSD | GC + DZ · T · çıkış IZ · periyot 10/13/20/50 |
| S022 | 4 | BTC/USDT, ETH/USDT, SPX500, XAUUSD | GC + EGIM · T · çıkış EGIM · periyot 10/21/50 |
| S005 | 3 | BTC/USDT, ETH/USDT, XAUUSD | GC + DZ+HTF · T · çıkış SH · periyot 3/5/15/45 |
| S006 | 3 | BTC/USDT, ETH/USDT, XAUUSD | OS + MACD · T · çıkış SH · periyot 50/100 |
| S010 | 3 | BTC/USDT, ETH/USDT, XAUUSD | KR + RSI · T · çıkış Y · periyot 5 |
| S019 | 3 | BTC/USDT, ETH/USDT, XAUUSD | KS + STO+RSI · T · çıkış TS · periyot 5/10 |
| S025 | 3 | BTC/USDT, ETH/USDT, XAUUSD | KS + - · T · çıkış Y · periyot 9/13/50 |
| S027 | 3 | BTC/USDT, ETH/USDT, XAUUSD | GC + CCI · T · çıkış Y · periyot 10/20 |
| S036 | 3 | BTC/USDT, ETH/USDT, SPX500 | KR + STORSI · T · çıkış FK · periyot HMA30 |
| S041 | 3 | BTC/USDT, ETH/USDT, XAUUSD | FK + RSI · T · çıkış SH · periyot 5 |
| S043 | 3 | BTC/USDT, ETH/USDT, XAUUSD | KR + - · K · çıkış Y · periyot HMA40 |
| S048 | 3 | BTC/USDT, ETH/USDT, XAUUSD | GC + - · T · çıkış Y · periyot 5/15 |
| S064 | 3 | BTC/USDT, ETH/USDT, XAUUSD | KS + FTARAF · T · çıkış Y · periyot 6/23 |
| S084 | 3 | BTC/USDT, ETH/USDT, XAUUSD | GC + HA · T · çıkış IZ · periyot 8 |
| S085 | 3 | BTC/USDT, SPX500, XAUUSD | MUM + PIN · T · çıkış Y · periyot 100/200 |
| S091 | 3 | BTC/USDT, Brent, XAUUSD | MUM + CEKIC+STO · K · çıkış Y · periyot 200 |
| S001 | 2 | BTC/USDT, ETH/USDT | DZ + HHHL · T · çıkış Y · periyot 20/40 |
| S003 | 2 | BTC/USDT, ETH/USDT | ZB + - · K · çıkış SH · periyot 5HL |
| S007 | 2 | BTC/USDT, ETH/USDT | OS + CCI · T · çıkış SH · periyot 40/80 |
| S008 | 2 | BTC/USDT, ETH/USDT | KS + RSI+STO+MACD+HTF · T · çıkış Y · periyot 5/10 |
| S013 | 2 | BTC/USDT, ETH/USDT | KS + FTARAF · T · çıkış TS · periyot 20/60/100 |
| S015 | 2 | BTC/USDT, ETH/USDT | DZ + - · T · çıkış SH · periyot 6/12/24/48 |
| S016 | 2 | BTC/USDT, ETH/USDT | ZB + - · T · çıkış Y · periyot LWMA5HL/50 |
| S017 | 2 | ETH/USDT, XAUUSD | SK + BB · T · çıkış Y · periyot 20 |
| S023 | 2 | BTC/USDT, ETH/USDT | KS + MUM · T · çıkış SH · periyot 14/50 |
| S024 | 2 | BTC/USDT, ETH/USDT | GC + IKIBACAK · T · çıkış SH · periyot 50/200 |
| S029 | 2 | BTC/USDT, ETH/USDT | GC + MUM · T · çıkış SH · periyot 20 |
| S030 | 2 | BTC/USDT, ETH/USDT | GC + - · T · çıkış SH · periyot 50 |
| S031 | 2 | BTC/USDT, ETH/USDT | DZ + - · T · çıkış SH · periyot 3/5/13-21 |
| S035 | 2 | BTC/USDT, ETH/USDT | OS + RSI-EMA · T · çıkış TS · periyot 21 |
| S037 | 2 | BTC/USDT, ETH/USDT | GC + HTF+MUM · T · çıkış SH · periyot 10/20 |
| S038 | 2 | BTC/USDT, ETH/USDT | KR + TUKENME+HAC · K · çıkış Y · periyot 10/20 |
| S039 | 2 | BTC/USDT, ETH/USDT | KR + PIVOT · T · çıkış SH · periyot 20 |
| S046 | 2 | BTC/USDT, ETH/USDT | KS + - · T · çıkış TS · periyot 10/20 |
| S047 | 2 | BTC/USDT, ETH/USDT | KS + - · T · çıkış TS · periyot 20/50 |
| S049 | 2 | BTC/USDT, ETH/USDT | KS + FTARAF · T · çıkış KS · periyot 9/13/50 |
| S051 | 2 | BTC/USDT, ETH/USDT | KS + BB · T · çıkış Y · periyot 5/8/13 |
| S052 | 2 | BTC/USDT, ETH/USDT | GC + EGIM · T · çıkış Y · periyot 50 |
| S054 | 2 | BTC/USDT, ETH/USDT | GC + BIRIKIM · T · çıkış Y · periyot 20 |
| S055 | 2 | BTC/USDT, ETH/USDT | GC + TEPKI · T · çıkış Y · periyot 21 |
| S056 | 2 | BTC/USDT, ETH/USDT | GC + - · T · çıkış Y · periyot 20/50 |
| S060 | 2 | BTC/USDT, ETH/USDT | KR + DIKDORTGEN · T · çıkış SH · periyot 20/200 |
| S061 | 2 | BTC/USDT, ETH/USDT | KS + HAC · T · çıkış Y · periyot 20/50 |
| S062 | 2 | BTC/USDT, ETH/USDT | KS + FTARAF · T · çıkış Y · periyot 50/200 |
| S066 | 2 | BTC/USDT, ETH/USDT | GC + - · T · çıkış Y · periyot 5 |
| S069 | 2 | BTC/USDT, ETH/USDT | KS + - · T · çıkış Y · periyot 50/200 |
| S070 | 2 | BTC/USDT, ETH/USDT | GC + HTF · T · çıkış Y · periyot 50 |
| S073 | 2 | BTC/USDT, ETH/USDT | GC + BB · T · çıkış Y · periyot 5/10 |
| S075 | 2 | BTC/USDT, ETH/USDT | GC + BB+MUM · T · çıkış Y · periyot 5/10 |
| S078 | 2 | BTC/USDT, ETH/USDT | GC + MUM · T · çıkış Y · periyot 34/55 |
| S080 | 2 | BTC/USDT, ETH/USDT | OS + RSI-EMA · T · çıkış Y · periyot 21 |
| S081 | 2 | BTC/USDT, ETH/USDT | GC + MUM · T · çıkış SH · periyot 20/50 |
| S082 | 2 | BTC/USDT, ETH/USDT | KS + EGIM · T · çıkış Y · periyot 15/40 |
| S086 | 2 | BTC/USDT, ETH/USDT | KS + - · T · çıkış Y · periyot 10/50 |
| S087 | 2 | BTC/USDT, ETH/USDT | GC + - · T · çıkış Y · periyot 50/200 |
| S090 | 2 | BTC/USDT, ETH/USDT | GC + - · T · çıkış Y · periyot 15 |
| S092 | 2 | BTC/USDT, ETH/USDT | FK + - · T · çıkış TS · periyot 10AY |
| S093 | 2 | BTC/USDT, ETH/USDT | KS + - · T · çıkış Y · periyot 10/21 |
| S094 | 2 | BTC/USDT, ETH/USDT | GC + STO · T · çıkış Y · periyot 200 |
| S095 | 2 | BTC/USDT, ETH/USDT | GC + FIB · T · çıkış Y · periyot 200 |
| S096 | 2 | BTC/USDT, ETH/USDT | GC + MUM · T · çıkış Y · periyot 200 |
| S097 | 2 | BTC/USDT, ETH/USDT | KS + - · T · çıkış Y · periyot 13/34 |
| S100 | 2 | BTC/USDT, ETH/USDT | OS + RSI+MACD · T · çıkış SH · periyot 200 |
| S004 | 1 | ETH/USDT | OS + RSI2 · T · çıkış OS · periyot 200 |
| S009 | 1 | BTC/USDT | GC + RSI · T · çıkış Y · periyot 24 |
| S018 | 1 | BTC/USDT | ZB + BB · T · çıkış SH · periyot 5/10 |
| S020 | 1 | XAUUSD | KS + STO · T · çıkış SH · periyot 2/4 |
| S021 | 1 | BTC/USDT | KS + STO+RSI+MACD · T · çıkış Y · periyot 10/20 |
| S033 | 1 | ETH/USDT | OS + %B · T · çıkış OS · periyot 200 |
| S042 | 1 | BTC/USDT | ZB + BB · T · çıkış Y · periyot 9 |
| S045 | 1 | ETH/USDT | OS + HA+STO · T · çıkış Y · periyot 100 |
| S050 | 1 | ETH/USDT | KS + - · T · çıkış FK · periyot 9/13/50 |
| S074 | 1 | BTC/USDT | ZB + BB · T · çıkış Y · periyot 5/10 |
| S079 | 1 | BTC/USDT | ZB + BB · T · çıkış Y · periyot 20 |
| S083 | 1 | BTC/USDT | KS + - · T · çıkış TS · periyot 3/6 |
| S002 | 0 | - | OS + OSC+2MA · T · çıkış FK · periyot ?/200 |
| S011 | 0 | - | GC + - · T · çıkış SH · periyot 200/633 |
| S014 | 0 | - | MUM + IB · T · çıkış SH · periyot 21 |
| S026 | 0 | - | OD + BB+MUM · K · çıkış OR · periyot 20 |
| S028 | 0 | - | OS + STO · T · çıkış SH · periyot 50/100 |
| S032 | 0 | - | OD + BB+REJIM · K · çıkış OR · periyot 20 |
| S034 | 0 | - | OS + - · T · çıkış Y · periyot 200 |
| S040 | 0 | - | MUM + BABY · K · çıkış Y · periyot 5 |
| S044 | 0 | - | OD + ZARF1 · K · çıkış OR · periyot 200 |
| S059 | 0 | - | OD + ATR · K · çıkış OR · periyot 20/200 |
| S065 | 0 | - | OD + ATR · K · çıkış Y · periyot 200 |
| S067 | 0 | - | GC + SD · T · çıkış OR · periyot 10 |
| S068 | 0 | - | OS + STO+EGIM · T · çıkış SH · periyot 10 |
| S071 | 0 | - | OD + SD · K · çıkış OR · periyot 200 |
| S076 | 0 | - | KS + RSI · T · çıkış Y · periyot 20/20 |
| S077 | 0 | - | OD + BB · K · çıkış OR · periyot 20 |
| S099 | 0 | - | KS + - · T · çıkış KS · periyot 50/250 |

## Test edilemeyenler ve nedenleri

| No | Strateji | Neden |
|---|---|---|
| S053 | GC + ORB · T · çıkış Y · periyot 200 | ORB (açılış aralığı) dakikalık/gün içi veri gerekiyor |
| S058 | OD + GAP · K · çıkış Y · periyot MA5 | gap eşiği ve MA5 uzaklık eşiği kartta sayısal değil; gün içi tetik yok |
| S063 | OD + VIX · K · çıkış Y · periyot 10 | VIX verisi yok (indirilmedi) |
| S072 | OD + GAP+HAC · K · çıkış SH · periyot 20 | açılışın ilk yarım saatindeki uç noktalar (dakikalık veri) gerekiyor |
| S088 | KS + SAAT · T · çıkış Y · periyot 5/13 | UTC saat penceresi kartta sayısal değil (Londra yakalama); 1d/4s'de hizalanamıyor |
| S089 | OD + GAP+VWAP · T · çıkış SH · periyot 5 | açılış gap + VWAP + 1m-5m gün içi veri gerekiyor |
| S098 | KS + - · T · çıkış TS · periyot 10/30 | kartta uygulanabilir kural yok ("uzun süreli düşüş trendi" tanımsız) |

## Strateji tanımları ve uygulama notları

| No | Strateji | Periyot | Durum | Uygulama notu |
|---|---|---|---|---|
| S001 | DZ + HHHL · T · çıkış Y · periyot 20/40 | 20/40 | test edildi | MA dizilimi oluşumu [20, 40]; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S002 | OS + OSC+2MA · T · çıkış FK · periyot ?/200 | ?/200 | test edildi | stokastik(5,3,3) 20/80 eşik; MA koşulu: fiyat EMA200 tarafı; ek token uygulanmadı: 2MA |
| S003 | ZB + - · K · çıkış SH · periyot 5HL | 5HL | test edildi | EMA5(High/Low) zarfı kapanış kırılımı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S004 | OS + RSI2 · T · çıkış OS · periyot 200 | 200 | test edildi | RSI(2) 10/90 eşik; MA koşulu: fiyat EMA200 tarafı; osilatör eşiğinde çıkış: RSI(14) 70/30 (varsayım) |
| S005 | GC + DZ+HTF · T · çıkış SH · periyot 3/5/15/45 | 3/5/15/45 | test edildi | trend EMA3 vs EMA45; geri çekilme + boğa/ayı kapanış; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S006 | OS + MACD · T · çıkış SH · periyot 50/100 | 50/100 | test edildi | MACD histogram sıfır geçişi; MA koşulu: fiyat EMA100 tarafı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S007 | OS + CCI · T · çıkış SH · periyot 40/80 | 40/80 | test edildi | CCI(20) ±100 eşik; MA koşulu: fiyat EMA80 tarafı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S008 | KS + RSI+STO+MACD+HTF · T · çıkış Y · periyot 5/10 | 5/10 | test edildi | EMA5/EMA10 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S009 | GC + RSI · T · çıkış Y · periyot 24 | 24 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S010 | KR + RSI · T · çıkış Y · periyot 5 | 5 | test edildi | KR MA kırılımı = fiyat EMA5 kesişimi (FK ile aynı tanım); çıkış kartta yok: ters sinyal + 2 ATR stop |
| S011 | GC + - · T · çıkış SH · periyot 200/633 | 200/633 | test edildi | trend EMA200 vs EMA633; geri çekilme + boğa/ayı kapanış; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S012 | GC + DZ · T · çıkış IZ · periyot 10/13/20/50 | 10/13/20/50 | test edildi | trend EMA10 vs EMA50; geri çekilme + boğa/ayı kapanış; iz süren çıkış: EMA10 |
| S013 | KS + FTARAF · T · çıkış TS · periyot 20/60/100 | 20/60/100 | test edildi | EMA20/EMA60 kesişimi; FTARAF: fiyat uzun MA tarafı (kartta açık değil: varsayım) |
| S014 | MUM + IB · T · çıkış SH · periyot 21 | 21 | test edildi | inside bar kırılımı; MA koşulu: fiyat EMA21 tarafı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S015 | DZ + - · T · çıkış SH · periyot 6/12/24/48 | 6/12/24/48 | test edildi | MA dizilimi oluşumu [6, 12, 24, 48]; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S016 | ZB + - · T · çıkış Y · periyot LWMA5HL/50 | LWMA5HL/50 | test edildi | EMA5(High/Low) zarfı kapanış kırılımı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S017 | SK + BB · T · çıkış Y · periyot 20 | 20 | test edildi | bant genişliği son 20 barın %20'si, SMA20 kırılımı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S018 | ZB + BB · T · çıkış SH · periyot 5/10 | 5/10 | test edildi | Bollinger bant kapanış kırılımı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S019 | KS + STO+RSI · T · çıkış TS · periyot 5/10 | 5/10 | test edildi | EMA5/EMA10 kesişimi |
| S020 | KS + STO · T · çıkış SH · periyot 2/4 | 2/4 | test edildi | EMA2/EMA4 kesişimi; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S021 | KS + STO+RSI+MACD · T · çıkış Y · periyot 10/20 | 10/20 | test edildi | EMA10/EMA20 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S022 | GC + EGIM · T · çıkış EGIM · periyot 10/21/50 | 10/21/50 | test edildi | trend EMA10 vs EMA50; geri çekilme + boğa/ayı kapanış |
| S023 | KS + MUM · T · çıkış SH · periyot 14/50 | 14/50 | test edildi | EMA14/EMA50 kesişimi; ek token uygulanmadı: MUM; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S024 | GC + IKIBACAK · T · çıkış SH · periyot 50/200 | 50/200 | test edildi | trend EMA50 vs EMA200; geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: IKIBACAK; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S025 | KS + - · T · çıkış Y · periyot 9/13/50 | 9/13/50 | test edildi | EMA9/EMA13 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S026 | OD + BB+MUM · K · çıkış OR · periyot 20 | 20 | test edildi | EMA20 ±2 SD bant dönüşü; ek token uygulanmadı: MUM; ortalamaya dönüşte çıkış: SMA20 |
| S027 | GC + CCI · T · çıkış Y · periyot 10/20 | 10/20 | test edildi | trend EMA10 vs EMA20; geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S028 | OS + STO · T · çıkış SH · periyot 50/100 | 50/100 | test edildi | stokastik(5,3,3) 20/80 eşik; MA koşulu: fiyat EMA100 tarafı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S029 | GC + MUM · T · çıkış SH · periyot 20 | 20 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: MUM; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S030 | GC + - · T · çıkış SH · periyot 50 | 50 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S031 | DZ + - · T · çıkış SH · periyot 3/5/13-21 | 3/5/13-21 | test edildi | MA dizilimi oluşumu [3, 5, 13, 21]; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S032 | OD + BB+REJIM · K · çıkış OR · periyot 20 | 20 | test edildi | EMA20 ±2 SD bant dönüşü; ek token uygulanmadı: REJIM; ortalamaya dönüşte çıkış: SMA20 |
| S033 | OS + %B · T · çıkış OS · periyot 200 | 200 | test edildi | %B 0/1 eşik; MA koşulu: fiyat EMA200 tarafı; osilatör eşiğinde çıkış: RSI(14) 70/30 (varsayım) |
| S034 | OS + - · T · çıkış Y · periyot 200 | 200 | test edildi | RSI(14) 30/70 eşik (eşik kartta açık değil: varsayım); MA koşulu: fiyat EMA200 tarafı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S035 | OS + RSI-EMA · T · çıkış TS · periyot 21 | 21 | test edildi | RSI(14) / EMA(RSI) çaprazı; MA koşulu: fiyat EMA21 tarafı |
| S036 | KR + STORSI · T · çıkış FK · periyot HMA30 | HMA30 | test edildi | KR MA kırılımı = fiyat EMA30 kesişimi (FK ile aynı tanım); ek token uygulanmadı: STORSI |
| S037 | GC + HTF+MUM · T · çıkış SH · periyot 10/20 | 10/20 | test edildi | trend EMA10 vs EMA20; geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: MUM; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S038 | KR + TUKENME+HAC · K · çıkış Y · periyot 10/20 | 10/20 | test edildi | KR MA kırılımı = fiyat EMA10 kesişimi (FK ile aynı tanım); ek token uygulanmadı: TUKENME; ek token uygulanmadı: HAC; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S039 | KR + PIVOT · T · çıkış SH · periyot 20 | 20 | test edildi | pivot kırılımı, EMA20 tarafı; ek token uygulanmadı: PIVOT; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S040 | MUM + BABY · K · çıkış Y · periyot 5 | 5 | test edildi | terk edilmiş bebek (1d gap yaklaşımı); MA koşulu: fiyat EMA5 tarafı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S041 | FK + RSI · T · çıkış SH · periyot 5 | 5 | test edildi | fiyat EMA5'yı kesiyor; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S042 | ZB + BB · T · çıkış Y · periyot 9 | 9 | test edildi | Bollinger bant kapanış kırılımı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S043 | KR + - · K · çıkış Y · periyot HMA40 | HMA40 | test edildi | KR MA kırılımı = fiyat EMA40 kesişimi (FK ile aynı tanım); çıkış kartta yok: ters sinyal + 2 ATR stop |
| S044 | OD + ZARF1 · K · çıkış OR · periyot 200 | 200 | test edildi | EMA200 ±2 SD bant dönüşü; ek token uygulanmadı: ZARF1; ortalamaya dönüşte çıkış: SMA20 |
| S045 | OS + HA+STO · T · çıkış Y · periyot 100 | 100 | test edildi | stokastik(5,3,3) 20/80 eşik; MA koşulu: fiyat EMA100 tarafı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S046 | KS + - · T · çıkış TS · periyot 10/20 | 10/20 | test edildi | EMA10/EMA20 kesişimi |
| S047 | KS + - · T · çıkış TS · periyot 20/50 | 20/50 | test edildi | EMA20/EMA50 kesişimi |
| S048 | GC + - · T · çıkış Y · periyot 5/15 | 5/15 | test edildi | trend EMA5 vs EMA15; geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S049 | KS + FTARAF · T · çıkış KS · periyot 9/13/50 | 9/13/50 | test edildi | EMA9/EMA13 kesişimi; FTARAF: fiyat uzun MA tarafı (kartta açık değil: varsayım) |
| S050 | KS + - · T · çıkış FK · periyot 9/13/50 | 9/13/50 | test edildi | EMA9/EMA13 kesişimi |
| S051 | KS + BB · T · çıkış Y · periyot 5/8/13 | 5/8/13 | test edildi | EMA5/EMA8 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S052 | GC + EGIM · T · çıkış Y · periyot 50 | 50 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S053 | GC + ORB · T · çıkış Y · periyot 200 | 200 | test edilemedi | ORB (açılış aralığı) dakikalık/gün içi veri gerekiyor |
| S054 | GC + BIRIKIM · T · çıkış Y · periyot 20 | 20 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: BIRIKIM; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S055 | GC + TEPKI · T · çıkış Y · periyot 21 | 21 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: TEPKI; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S056 | GC + - · T · çıkış Y · periyot 20/50 | 20/50 | test edildi | trend EMA20 vs EMA50; geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S057 | FK + - · T · çıkış TS · periyot 50 | 50 | test edildi | fiyat EMA50'yı kesiyor |
| S058 | OD + GAP · K · çıkış Y · periyot MA5 | MA5 | test edilemedi | gap eşiği ve MA5 uzaklık eşiği kartta sayısal değil; gün içi tetik yok |
| S059 | OD + ATR · K · çıkış OR · periyot 20/200 | 20/200 | test edildi | EMA20'dan 2 ATR sapma + dönüş (2 ATR eşiği varsayımı); ortalamaya dönüşte çıkış: SMA20 |
| S060 | KR + DIKDORTGEN · T · çıkış SH · periyot 20/200 | 20/200 | test edildi | KR MA kırılımı = fiyat EMA20 kesişimi (FK ile aynı tanım); ek token uygulanmadı: DIKDORTGEN; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S061 | KS + HAC · T · çıkış Y · periyot 20/50 | 20/50 | test edildi | EMA20/EMA50 kesişimi; ek token uygulanmadı: HAC; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S062 | KS + FTARAF · T · çıkış Y · periyot 50/200 | 50/200 | test edildi | EMA50/EMA200 kesişimi; FTARAF: fiyat uzun MA tarafı (kartta açık değil: varsayım); çıkış kartta yok: ters sinyal + 2 ATR stop |
| S063 | OD + VIX · K · çıkış Y · periyot 10 | 10 | test edilemedi | VIX verisi yok (indirilmedi) |
| S064 | KS + FTARAF · T · çıkış Y · periyot 6/23 | 6/23 | test edildi | EMA6/EMA23 kesişimi; FTARAF: fiyat uzun MA tarafı (kartta açık değil: varsayım); çıkış kartta yok: ters sinyal + 2 ATR stop |
| S065 | OD + ATR · K · çıkış Y · periyot 200 | 200 | test edildi | EMA200'dan 2 ATR sapma + dönüş (2 ATR eşiği varsayımı); çıkış kartta yok: ters sinyal + 2 ATR stop |
| S066 | GC + - · T · çıkış Y · periyot 5 | 5 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S067 | GC + SD · T · çıkış OR · periyot 10 | 10 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: SD; ortalamaya dönüşte çıkış: SMA20 |
| S068 | OS + STO+EGIM · T · çıkış SH · periyot 10 | 10 | test edildi | stokastik(5,3,3) 20/80 eşik; MA koşulu: fiyat EMA10 tarafı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S069 | KS + - · T · çıkış Y · periyot 50/200 | 50/200 | test edildi | EMA50/EMA200 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S070 | GC + HTF · T · çıkış Y · periyot 50 | 50 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S071 | OD + SD · K · çıkış OR · periyot 200 | 200 | test edildi | EMA200 ±2 SD bant dönüşü; ek token uygulanmadı: SD; ortalamaya dönüşte çıkış: SMA20 |
| S072 | OD + GAP+HAC · K · çıkış SH · periyot 20 | 20 | test edilemedi | açılışın ilk yarım saatindeki uç noktalar (dakikalık veri) gerekiyor |
| S073 | GC + BB · T · çıkış Y · periyot 5/10 | 5/10 | test edildi | trend EMA5 vs EMA10; geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S074 | ZB + BB · T · çıkış Y · periyot 5/10 | 5/10 | test edildi | Bollinger bant kapanış kırılımı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S075 | GC + BB+MUM · T · çıkış Y · periyot 5/10 | 5/10 | test edildi | trend EMA5 vs EMA10; geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: MUM; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S076 | KS + RSI · T · çıkış Y · periyot 20/20 | 20/20 | test edildi | EMA20/EMA20 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S077 | OD + BB · K · çıkış OR · periyot 20 | 20 | test edildi | EMA20 ±2 SD bant dönüşü; ortalamaya dönüşte çıkış: SMA20 |
| S078 | GC + MUM · T · çıkış Y · periyot 34/55 | 34/55 | test edildi | trend EMA34 vs EMA55; geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: MUM; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S079 | ZB + BB · T · çıkış Y · periyot 20 | 20 | test edildi | Bollinger bant kapanış kırılımı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S080 | OS + RSI-EMA · T · çıkış Y · periyot 21 | 21 | test edildi | RSI(14) / EMA(RSI) çaprazı; MA koşulu: fiyat EMA21 tarafı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S081 | GC + MUM · T · çıkış SH · periyot 20/50 | 20/50 | test edildi | trend EMA20 vs EMA50; geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: MUM; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |
| S082 | KS + EGIM · T · çıkış Y · periyot 15/40 | 15/40 | test edildi | EMA15/EMA40 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S083 | KS + - · T · çıkış TS · periyot 3/6 | 3/6 | test edildi | EMA3/EMA6 kesişimi |
| S084 | GC + HA · T · çıkış IZ · periyot 8 | 8 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; iz süren çıkış: EMA8 |
| S085 | MUM + PIN · T · çıkış Y · periyot 100/200 | 100/200 | test edildi | pin bar / çekiç; MA koşulu: fiyat EMA100 tarafı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S086 | KS + - · T · çıkış Y · periyot 10/50 | 10/50 | test edildi | EMA10/EMA50 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S087 | GC + - · T · çıkış Y · periyot 50/200 | 50/200 | test edildi | trend EMA50 vs EMA200; geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S088 | KS + SAAT · T · çıkış Y · periyot 5/13 | 5/13 | test edilemedi | UTC saat penceresi kartta sayısal değil (Londra yakalama); 1d/4s'de hizalanamıyor |
| S089 | OD + GAP+VWAP · T · çıkış SH · periyot 5 | 5 | test edilemedi | açılış gap + VWAP + 1m-5m gün içi veri gerekiyor |
| S090 | GC + - · T · çıkış Y · periyot 15 | 15 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S091 | MUM + CEKIC+STO · K · çıkış Y · periyot 200 | 200 | test edildi | pin bar / çekiç; MA koşulu: fiyat EMA200 tarafı; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S092 | FK + - · T · çıkış TS · periyot 10AY | 10AY | test edildi | fiyat EMA210'yı kesiyor |
| S093 | KS + - · T · çıkış Y · periyot 10/21 | 10/21 | test edildi | EMA10/EMA21 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S094 | GC + STO · T · çıkış Y · periyot 200 | 200 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S095 | GC + FIB · T · çıkış Y · periyot 200 | 200 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: FIB; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S096 | GC + MUM · T · çıkış Y · periyot 200 | 200 | test edildi | trend: EMA eğimi (kartta trend tanımı yok); geri çekilme + boğa/ayı kapanış; ek token uygulanmadı: MUM; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S097 | KS + - · T · çıkış Y · periyot 13/34 | 13/34 | test edildi | EMA13/EMA34 kesişimi; çıkış kartta yok: ters sinyal + 2 ATR stop |
| S098 | KS + - · T · çıkış TS · periyot 10/30 | 10/30 | test edilemedi | kartta uygulanabilir kural yok ("uzun süreli düşüş trendi" tanımsız) |
| S099 | KS + - · T · çıkış KS · periyot 50/250 | 50/250 | test edildi | EMA50/EMA250 kesişimi |
| S100 | OS + RSI+MACD · T · çıkış SH · periyot 200 | 200 | test edildi | MACD histogram sıfır geçişi; MA koşulu: fiyat EMA200 tarafı; kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal) |

## Tüm sonuçlar (strateji × seri × dönem)

| No | Seri | Dönem | İşlem | Kazanma | PF | Toplam getiri | Maks. düşüş | Al-ve-tut getiri | Not |
|---|---|---|---|---|---|---|---|---|---|
| S001 | BTC 1d | İç | 31 | 45.2% | 4.88 | 939.87% | -44.51% | 486.84% |  |
| S001 | BTC 1d | Dış | 21 | 42.9% | 3.85 | 294.55% | -41.12% | 2.95% | yetersiz örnek |
| S001 | BTC 4h | İç | 198 | 20.7% | 1.17 | 2.01% | -72.60% | 486.84% |  |
| S001 | BTC 4h | Dış | 140 | 27.9% | 1.49 | 117.36% | -51.37% | 3.15% |  |
| S001 | ETH 1d | İç | 27 | 40.7% | 5.01 | 953.17% | -63.95% | 1664.23% | yetersiz örnek |
| S001 | ETH 1d | Dış | 17 | 47.1% | 3.90 | 429.55% | -40.40% | -41.33% | yetersiz örnek |
| S001 | ETH 4h | İç | 194 | 28.9% | 1.55 | 463.76% | -56.57% | 1664.23% |  |
| S001 | ETH 4h | Dış | 141 | 27.7% | 1.58 | 232.38% | -56.20% | -41.38% |  |
| S001 | XAUUSD 1d (GC=F) | İç | 22 | 31.8% | 1.15 | 2.85% | -21.58% | 36.39% | yetersiz örnek |
| S001 | XAUUSD 1d (GC=F) | Dış | 9 | 22.2% | 3.70 | 46.86% | -27.43% | 82.42% | yetersiz örnek |
| S001 | Brent 1d (BZ=F) | İç | 19 | 47.4% | 4.16 | 198.28% | -48.50% | 15.83% | yetersiz örnek |
| S001 | Brent 1d (BZ=F) | Dış | 18 | 44.4% | 1.60 | 19.44% | -35.58% | 18.61% | yetersiz örnek |
| S001 | SPX500 1d (^GSPC) | İç | 18 | 27.8% | 1.43 | 13.06% | -29.45% | 46.92% | yetersiz örnek |
| S001 | SPX500 1d (^GSPC) | Dış | 11 | 36.4% | 1.64 | 10.10% | -16.90% | 53.69% | yetersiz örnek |
| S002 | BTC 1d | İç | 38 | 36.8% | 0.56 | -30.92% | -38.45% | 486.84% |  |
| S002 | BTC 1d | Dış | 36 | 33.3% | 1.16 | 0.72% | -22.93% | 2.95% |  |
| S002 | BTC 4h | İç | 232 | 34.5% | 0.99 | -19.54% | -64.34% | 486.84% |  |
| S002 | BTC 4h | Dış | 231 | 26.8% | 0.89 | -22.63% | -42.14% | 3.15% |  |
| S002 | ETH 1d | İç | 39 | 43.6% | 0.50 | -45.20% | -52.73% | 1664.23% |  |
| S002 | ETH 1d | Dış | 28 | 42.9% | 1.53 | 21.50% | -32.33% | -41.33% | yetersiz örnek |
| S002 | ETH 4h | İç | 235 | 41.3% | 1.25 | 42.62% | -38.07% | 1664.23% |  |
| S002 | ETH 4h | Dış | 195 | 31.8% | 0.85 | -26.55% | -48.69% | -41.38% |  |
| S002 | XAUUSD 1d (GC=F) | İç | 37 | 51.4% | 1.03 | 0.13% | -14.43% | 36.39% |  |
| S002 | XAUUSD 1d (GC=F) | Dış | 25 | 40.0% | 1.85 | 11.69% | -10.78% | 82.42% | yetersiz örnek |
| S002 | Brent 1d (BZ=F) | İç | 39 | 38.5% | 1.69 | 22.80% | -50.97% | 15.83% |  |
| S002 | Brent 1d (BZ=F) | Dış | 29 | 41.4% | 0.55 | -14.28% | -22.94% | 18.61% | yetersiz örnek |
| S002 | SPX500 1d (^GSPC) | İç | 36 | 33.3% | 0.46 | -22.78% | -23.33% | 46.92% |  |
| S002 | SPX500 1d (^GSPC) | Dış | 23 | 43.5% | 1.64 | 9.27% | -10.16% | 53.69% | yetersiz örnek |
| S003 | BTC 1d | İç | 138 | 27.5% | 1.16 | -12.94% | -65.90% | 486.84% |  |
| S003 | BTC 1d | Dış | 96 | 39.6% | 1.43 | 68.86% | -54.21% | 2.95% |  |
| S003 | BTC 4h | İç | 723 | 31.4% | 1.04 | -36.18% | -80.48% | 486.84% |  |
| S003 | BTC 4h | Dış | 567 | 33.0% | 1.05 | -0.35% | -47.44% | 3.15% |  |
| S003 | ETH 1d | İç | 138 | 31.2% | 1.22 | -11.13% | -86.93% | 1664.23% |  |
| S003 | ETH 1d | Dış | 90 | 33.3% | 1.43 | 94.34% | -54.83% | -41.33% |  |
| S003 | ETH 4h | İç | 743 | 33.6% | 1.14 | 43.66% | -83.56% | 1664.23% |  |
| S003 | ETH 4h | Dış | 562 | 32.0% | 1.04 | -28.97% | -62.72% | -41.38% |  |
| S003 | XAUUSD 1d (GC=F) | İç | 88 | 31.8% | 0.84 | -17.34% | -28.54% | 36.39% |  |
| S003 | XAUUSD 1d (GC=F) | Dış | 67 | 35.8% | 1.07 | 0.23% | -31.65% | 82.42% |  |
| S003 | Brent 1d (BZ=F) | İç | 88 | 36.4% | 1.85 | 213.67% | -53.85% | 15.83% |  |
| S003 | Brent 1d (BZ=F) | Dış | 79 | 24.1% | 0.84 | -36.92% | -62.19% | 18.61% |  |
| S003 | SPX500 1d (^GSPC) | İç | 120 | 33.3% | 0.80 | -31.32% | -50.67% | 46.92% |  |
| S003 | SPX500 1d (^GSPC) | Dış | 88 | 30.7% | 0.75 | -22.26% | -31.21% | 53.69% |  |
| S004 | BTC 1d | İç | 36 | 36.1% | 1.14 | -10.55% | -55.41% | 486.84% |  |
| S004 | BTC 1d | Dış | 23 | 39.1% | 1.02 | -8.21% | -35.68% | 2.95% | yetersiz örnek |
| S004 | BTC 4h | İç | 186 | 38.7% | 1.25 | 110.74% | -43.42% | 486.84% |  |
| S004 | BTC 4h | Dış | 153 | 34.0% | 1.06 | 0.68% | -47.70% | 3.15% |  |
| S004 | ETH 1d | İç | 37 | 29.7% | 0.79 | -75.48% | -83.85% | 1664.23% |  |
| S004 | ETH 1d | Dış | 26 | 26.9% | 0.74 | -53.45% | -70.41% | -41.33% | yetersiz örnek |
| S004 | ETH 4h | İç | 211 | 41.2% | 1.40 | 452.38% | -49.30% | 1664.23% |  |
| S004 | ETH 4h | Dış | 146 | 40.4% | 1.23 | 70.24% | -44.40% | -41.38% |  |
| S004 | XAUUSD 1d (GC=F) | İç | 23 | 43.5% | 1.58 | 23.28% | -13.07% | 36.39% | yetersiz örnek |
| S004 | XAUUSD 1d (GC=F) | Dış | 14 | 57.1% | 1.77 | 24.99% | -28.01% | 82.42% | yetersiz örnek |
| S004 | Brent 1d (BZ=F) | İç | 24 | 45.8% | 1.99 | 104.93% | -31.57% | 15.83% | yetersiz örnek |
| S004 | Brent 1d (BZ=F) | Dış | 16 | 31.2% | 1.03 | -7.81% | -40.42% | 18.61% | yetersiz örnek |
| S004 | SPX500 1d (^GSPC) | İç | 22 | 31.8% | 1.25 | 8.92% | -21.06% | 46.92% | yetersiz örnek |
| S004 | SPX500 1d (^GSPC) | Dış | 13 | 38.5% | 2.06 | 18.41% | -11.63% | 53.69% | yetersiz örnek |
| S005 | BTC 1d | İç | 67 | 37.3% | 2.05 | 393.16% | -61.01% | 486.84% |  |
| S005 | BTC 1d | Dış | 49 | 32.7% | 1.85 | 116.46% | -40.28% | 2.95% |  |
| S005 | BTC 4h | İç | 416 | 35.1% | 1.33 | 280.97% | -43.86% | 486.84% |  |
| S005 | BTC 4h | Dış | 311 | 34.4% | 1.14 | 31.57% | -38.37% | 3.15% |  |
| S005 | ETH 1d | İç | 65 | 43.1% | 2.01 | 342.34% | -62.04% | 1664.23% |  |
| S005 | ETH 1d | Dış | 46 | 30.4% | 1.79 | 168.80% | -56.81% | -41.33% |  |
| S005 | ETH 4h | İç | 424 | 32.1% | 1.33 | 353.75% | -65.47% | 1664.23% |  |
| S005 | ETH 4h | Dış | 299 | 32.8% | 1.34 | 194.64% | -47.40% | -41.38% |  |
| S005 | XAUUSD 1d (GC=F) | İç | 52 | 28.8% | 0.84 | -12.91% | -30.93% | 36.39% |  |
| S005 | XAUUSD 1d (GC=F) | Dış | 32 | 43.8% | 2.41 | 66.27% | -13.81% | 82.42% |  |
| S005 | Brent 1d (BZ=F) | İç | 42 | 35.7% | 1.52 | 39.88% | -53.07% | 15.83% |  |
| S005 | Brent 1d (BZ=F) | Dış | 45 | 17.8% | 0.55 | -61.50% | -62.62% | 18.61% |  |
| S005 | SPX500 1d (^GSPC) | İç | 44 | 47.7% | 1.33 | 14.88% | -21.66% | 46.92% |  |
| S005 | SPX500 1d (^GSPC) | Dış | 31 | 38.7% | 0.95 | -3.45% | -20.76% | 53.69% |  |
| S006 | BTC 1d | İç | 47 | 36.2% | 2.94 | 566.44% | -31.57% | 486.84% |  |
| S006 | BTC 1d | Dış | 40 | 35.0% | 1.42 | 29.53% | -34.83% | 2.95% |  |
| S006 | BTC 4h | İç | 331 | 34.4% | 1.29 | 136.15% | -54.96% | 486.84% |  |
| S006 | BTC 4h | Dış | 250 | 32.4% | 1.17 | 34.18% | -40.17% | 3.15% |  |
| S006 | ETH 1d | İç | 54 | 38.9% | 1.98 | 285.02% | -44.93% | 1664.23% |  |
| S006 | ETH 1d | Dış | 47 | 29.8% | 1.56 | 84.15% | -54.65% | -41.33% |  |
| S006 | ETH 4h | İç | 336 | 31.8% | 1.28 | 162.05% | -57.80% | 1664.23% |  |
| S006 | ETH 4h | Dış | 241 | 28.6% | 1.25 | 68.95% | -49.42% | -41.38% |  |
| S006 | XAUUSD 1d (GC=F) | İç | 42 | 33.3% | 1.17 | 6.11% | -13.43% | 36.39% |  |
| S006 | XAUUSD 1d (GC=F) | Dış | 31 | 41.9% | 1.59 | 20.78% | -22.72% | 82.42% |  |
| S006 | Brent 1d (BZ=F) | İç | 43 | 37.2% | 1.57 | 35.53% | -50.88% | 15.83% |  |
| S006 | Brent 1d (BZ=F) | Dış | 29 | 13.8% | 0.60 | -40.15% | -41.50% | 18.61% | yetersiz örnek |
| S006 | SPX500 1d (^GSPC) | İç | 39 | 33.3% | 0.78 | -10.66% | -19.39% | 46.92% |  |
| S006 | SPX500 1d (^GSPC) | Dış | 33 | 39.4% | 0.70 | -6.42% | -16.61% | 53.69% |  |
| S007 | BTC 1d | İç | 18 | 22.2% | 0.72 | -37.84% | -46.48% | 486.84% | yetersiz örnek |
| S007 | BTC 1d | Dış | 13 | 30.8% | 0.38 | -32.42% | -33.30% | 2.95% | yetersiz örnek |
| S007 | BTC 4h | İç | 92 | 40.2% | 0.93 | -18.05% | -32.91% | 486.84% |  |
| S007 | BTC 4h | Dış | 65 | 50.8% | 2.35 | 114.29% | -14.18% | 3.15% |  |
| S007 | ETH 1d | İç | 13 | 46.2% | 0.60 | -34.79% | -45.37% | 1664.23% | yetersiz örnek |
| S007 | ETH 1d | Dış | 15 | 33.3% | 1.54 | 22.15% | -47.34% | -41.33% | yetersiz örnek |
| S007 | ETH 4h | İç | 83 | 49.4% | 1.36 | 58.49% | -26.84% | 1664.23% |  |
| S007 | ETH 4h | Dış | 67 | 59.7% | 2.21 | 155.73% | -19.15% | -41.38% |  |
| S007 | XAUUSD 1d (GC=F) | İç | 10 | 30.0% | 0.72 | -4.25% | -14.61% | 36.39% | yetersiz örnek |
| S007 | XAUUSD 1d (GC=F) | Dış | 5 | 80.0% | 11.01 | 7.51% | -3.45% | 82.42% | yetersiz örnek |
| S007 | Brent 1d (BZ=F) | İç | 10 | 50.0% | 0.40 | -21.41% | -31.62% | 15.83% | yetersiz örnek |
| S007 | Brent 1d (BZ=F) | Dış | 6 | 33.3% | 0.51 | -7.47% | -13.59% | 18.61% | yetersiz örnek |
| S007 | SPX500 1d (^GSPC) | İç | 7 | 42.9% | 0.70 | -3.83% | -10.46% | 46.92% | yetersiz örnek |
| S007 | SPX500 1d (^GSPC) | Dış | 11 | 36.4% | 0.76 | -4.18% | -10.71% | 53.69% | yetersiz örnek |
| S008 | BTC 1d | İç | 13 | 46.2% | 6.89 | 282.24% | -23.15% | 486.84% | yetersiz örnek |
| S008 | BTC 1d | Dış | 9 | 33.3% | 2.28 | 18.28% | -19.36% | 2.95% | yetersiz örnek |
| S008 | BTC 4h | İç | 110 | 33.6% | 2.16 | 244.24% | -42.39% | 486.84% |  |
| S008 | BTC 4h | Dış | 65 | 38.5% | 1.64 | 43.11% | -19.79% | 3.15% |  |
| S008 | ETH 1d | İç | 12 | 41.7% | 2.55 | 56.64% | -23.23% | 1664.23% | yetersiz örnek |
| S008 | ETH 1d | Dış | 16 | 25.0% | 1.58 | 29.05% | -45.12% | -41.33% | yetersiz örnek |
| S008 | ETH 4h | İç | 101 | 30.7% | 1.11 | 3.29% | -40.41% | 1664.23% |  |
| S008 | ETH 4h | Dış | 84 | 29.8% | 2.08 | 193.26% | -29.07% | -41.38% |  |
| S008 | XAUUSD 1d (GC=F) | İç | 12 | 8.3% | 0.39 | -9.51% | -14.98% | 36.39% | yetersiz örnek |
| S008 | XAUUSD 1d (GC=F) | Dış | 4 | 25.0% | 4.93 | 10.63% | -5.57% | 82.42% | yetersiz örnek |
| S008 | Brent 1d (BZ=F) | İç | 8 | 62.5% | 2.06 | 10.91% | -17.72% | 15.83% | yetersiz örnek |
| S008 | Brent 1d (BZ=F) | Dış | 5 | 20.0% | 0.17 | -10.94% | -16.32% | 18.61% | yetersiz örnek |
| S008 | SPX500 1d (^GSPC) | İç | 6 | 50.0% | 1.87 | 5.72% | -5.42% | 46.92% | yetersiz örnek |
| S008 | SPX500 1d (^GSPC) | Dış | 2 | 50.0% | 0.89 | -0.28% | -3.58% | 53.69% | yetersiz örnek |
| S009 | BTC 1d | İç | 42 | 33.3% | 3.34 | 763.17% | -60.22% | 486.84% |  |
| S009 | BTC 1d | Dış | 33 | 36.4% | 2.28 | 180.02% | -41.83% | 2.95% |  |
| S009 | BTC 4h | İç | 306 | 24.5% | 1.22 | 57.63% | -69.47% | 486.84% |  |
| S009 | BTC 4h | Dış | 224 | 24.1% | 1.46 | 169.20% | -54.58% | 3.15% |  |
| S009 | ETH 1d | İç | 45 | 26.7% | 2.33 | 191.81% | -81.89% | 1664.23% |  |
| S009 | ETH 1d | Dış | 29 | 34.5% | 1.97 | 146.61% | -63.53% | -41.33% | yetersiz örnek |
| S009 | ETH 4h | İç | 296 | 27.7% | 1.32 | 178.50% | -73.95% | 1664.23% |  |
| S009 | ETH 4h | Dış | 255 | 23.5% | 1.13 | 10.18% | -75.78% | -41.38% |  |
| S009 | XAUUSD 1d (GC=F) | İç | 38 | 23.7% | 1.15 | 4.04% | -22.70% | 36.39% |  |
| S009 | XAUUSD 1d (GC=F) | Dış | 26 | 38.5% | 1.63 | 22.01% | -28.10% | 82.42% | yetersiz örnek |
| S009 | Brent 1d (BZ=F) | İç | 28 | 32.1% | 1.32 | 14.29% | -69.01% | 15.83% | yetersiz örnek |
| S009 | Brent 1d (BZ=F) | Dış | 33 | 27.3% | 0.75 | -33.39% | -52.09% | 18.61% |  |
| S009 | SPX500 1d (^GSPC) | İç | 33 | 33.3% | 1.05 | -0.57% | -22.33% | 46.92% |  |
| S009 | SPX500 1d (^GSPC) | Dış | 22 | 22.7% | 0.95 | -3.55% | -20.67% | 53.69% | yetersiz örnek |
| S010 | BTC 1d | İç | 199 | 29.6% | 1.56 | 247.99% | -63.49% | 486.84% |  |
| S010 | BTC 1d | Dış | 144 | 34.0% | 1.55 | 118.13% | -38.89% | 2.95% |  |
| S010 | BTC 4h | İç | 1297 | 26.0% | 0.95 | -67.97% | -88.35% | 486.84% |  |
| S010 | BTC 4h | Dış | 921 | 26.9% | 0.93 | -49.08% | -73.90% | 3.15% |  |
| S010 | ETH 1d | İç | 211 | 25.6% | 1.33 | 85.97% | -69.33% | 1664.23% |  |
| S010 | ETH 1d | Dış | 152 | 27.6% | 1.52 | 159.06% | -51.32% | -41.33% |  |
| S010 | ETH 4h | İç | 1224 | 28.8% | 1.08 | 20.36% | -61.02% | 1664.23% |  |
| S010 | ETH 4h | Dış | 937 | 25.3% | 1.05 | -11.36% | -66.79% | -41.38% |  |
| S010 | XAUUSD 1d (GC=F) | İç | 138 | 29.0% | 0.79 | -20.67% | -32.73% | 36.39% |  |
| S010 | XAUUSD 1d (GC=F) | Dış | 100 | 37.0% | 1.34 | 23.54% | -21.66% | 82.42% |  |
| S010 | Brent 1d (BZ=F) | İç | 133 | 43.6% | 2.39 | 406.03% | -30.93% | 15.83% |  |
| S010 | Brent 1d (BZ=F) | Dış | 109 | 33.9% | 1.08 | 0.81% | -43.36% | 18.61% |  |
| S010 | SPX500 1d (^GSPC) | İç | 144 | 35.4% | 0.89 | -15.97% | -41.58% | 46.92% |  |
| S010 | SPX500 1d (^GSPC) | Dış | 105 | 35.2% | 0.65 | -23.84% | -31.00% | 53.69% |  |
| S011 | BTC 1d | İç | 7 | 14.3% | 3.80 | 63.37% | -77.04% | 486.84% | yetersiz örnek |
| S011 | BTC 1d | Dış | 5 | 40.0% | 4.48 | 82.19% | -49.53% | 2.95% | yetersiz örnek |
| S011 | BTC 4h | İç | 15 | 20.0% | 10.51 | 685.41% | -50.96% | 486.84% | yetersiz örnek |
| S011 | BTC 4h | Dış | 25 | 12.0% | 1.70 | 28.06% | -37.41% | 3.15% | yetersiz örnek |
| S011 | ETH 1d | İç | 7 | 14.3% | 14.03 | 375.96% | -79.30% | 1664.23% | yetersiz örnek |
| S011 | ETH 1d | Dış | 7 | 14.3% | 1.23 | -5.72% | -54.78% | -41.33% | yetersiz örnek |
| S011 | ETH 4h | İç | 22 | 18.2% | 12.32 | 865.57% | -64.81% | 1664.23% | yetersiz örnek |
| S011 | ETH 4h | Dış | 24 | 8.3% | 0.65 | -32.38% | -71.47% | -41.38% | yetersiz örnek |
| S011 | XAUUSD 1d (GC=F) | İç | 1 | 100.0% | ∞ | 34.67% | -21.19% | 36.39% | yetersiz örnek |
| S011 | XAUUSD 1d (GC=F) | Dış | 3 | 0.0% | 0.00 | -14.98% | -16.14% | 82.42% | yetersiz örnek |
| S011 | Brent 1d (BZ=F) | İç | 2 | 50.0% | 0.79 | -1.50% | -43.87% | 15.83% | yetersiz örnek |
| S011 | Brent 1d (BZ=F) | Dış | 5 | 20.0% | 0.46 | -11.92% | -32.48% | 18.61% | yetersiz örnek |
| S011 | SPX500 1d (^GSPC) | İç | 2 | 50.0% | 13.26 | 54.15% | -25.43% | 46.92% | yetersiz örnek |
| S011 | SPX500 1d (^GSPC) | Dış | 2 | 50.0% | 8.63 | 24.18% | -11.62% | 53.69% | yetersiz örnek |
| S012 | BTC 1d | İç | 103 | 24.3% | 1.67 | 160.66% | -51.69% | 486.84% |  |
| S012 | BTC 1d | Dış | 76 | 30.3% | 1.78 | 102.12% | -40.99% | 2.95% |  |
| S012 | BTC 4h | İç | 672 | 25.4% | 1.07 | 2.97% | -70.09% | 486.84% |  |
| S012 | BTC 4h | Dış | 484 | 25.4% | 1.11 | 21.83% | -38.08% | 3.15% |  |
| S012 | ETH 1d | İç | 115 | 29.6% | 1.74 | 302.11% | -66.87% | 1664.23% |  |
| S012 | ETH 1d | Dış | 75 | 28.0% | 1.87 | 200.24% | -31.87% | -41.33% |  |
| S012 | ETH 4h | İç | 634 | 26.7% | 1.20 | 96.69% | -59.53% | 1664.23% |  |
| S012 | ETH 4h | Dış | 467 | 22.5% | 1.03 | -20.65% | -69.94% | -41.38% |  |
| S012 | XAUUSD 1d (GC=F) | İç | 73 | 31.5% | 1.06 | 1.83% | -22.54% | 36.39% |  |
| S012 | XAUUSD 1d (GC=F) | Dış | 49 | 40.8% | 1.96 | 47.97% | -23.73% | 82.42% |  |
| S012 | Brent 1d (BZ=F) | İç | 58 | 39.7% | 2.51 | 156.46% | -33.41% | 15.83% |  |
| S012 | Brent 1d (BZ=F) | Dış | 58 | 37.9% | 1.20 | 3.75% | -41.55% | 18.61% |  |
| S012 | SPX500 1d (^GSPC) | İç | 65 | 35.4% | 0.63 | -23.13% | -29.98% | 46.92% |  |
| S012 | SPX500 1d (^GSPC) | Dış | 43 | 46.5% | 1.31 | 6.98% | -9.33% | 53.69% |  |
| S013 | BTC 1d | İç | 23 | 30.4% | 4.84 | 672.84% | -47.72% | 486.84% | yetersiz örnek |
| S013 | BTC 1d | Dış | 16 | 18.8% | 1.21 | -6.09% | -51.35% | 2.95% | yetersiz örnek |
| S013 | BTC 4h | İç | 145 | 23.4% | 1.81 | 540.32% | -51.97% | 486.84% |  |
| S013 | BTC 4h | Dış | 93 | 32.3% | 2.25 | 283.24% | -37.69% | 3.15% |  |
| S013 | ETH 1d | İç | 19 | 42.1% | 6.54 | 1374.55% | -66.33% | 1664.23% | yetersiz örnek |
| S013 | ETH 1d | Dış | 9 | 66.7% | 7.31 | 278.82% | -51.95% | -41.33% | yetersiz örnek |
| S013 | ETH 4h | İç | 122 | 25.4% | 2.80 | 4476.69% | -41.10% | 1664.23% |  |
| S013 | ETH 4h | Dış | 102 | 25.5% | 1.71 | 237.70% | -52.68% | -41.38% |  |
| S013 | XAUUSD 1d (GC=F) | İç | 18 | 22.2% | 0.44 | -19.57% | -24.78% | 36.39% | yetersiz örnek |
| S013 | XAUUSD 1d (GC=F) | Dış | 4 | 25.0% | 0.68 | -5.34% | -15.06% | 82.42% | yetersiz örnek |
| S013 | Brent 1d (BZ=F) | İç | 14 | 42.9% | 3.93 | 159.84% | -56.98% | 15.83% | yetersiz örnek |
| S013 | Brent 1d (BZ=F) | Dış | 12 | 33.3% | 0.96 | -9.10% | -40.84% | 18.61% | yetersiz örnek |
| S013 | SPX500 1d (^GSPC) | İç | 15 | 33.3% | 2.23 | 32.32% | -28.18% | 46.92% | yetersiz örnek |
| S013 | SPX500 1d (^GSPC) | Dış | 5 | 40.0% | 2.31 | 9.90% | -17.80% | 53.69% | yetersiz örnek |
| S014 | BTC 1d | İç | 58 | 37.9% | 2.75 | 849.38% | -43.93% | 486.84% |  |
| S014 | BTC 1d | Dış | 51 | 27.5% | 0.98 | -25.27% | -67.59% | 2.95% |  |
| S014 | BTC 4h | İç | 345 | 30.7% | 1.06 | -24.86% | -80.10% | 486.84% |  |
| S014 | BTC 4h | Dış | 271 | 34.7% | 1.18 | 44.29% | -41.08% | 3.15% |  |
| S014 | ETH 1d | İç | 57 | 47.4% | 2.49 | 601.47% | -59.82% | 1664.23% |  |
| S014 | ETH 1d | Dış | 46 | 30.4% | 1.06 | -30.03% | -64.48% | -41.33% |  |
| S014 | ETH 4h | İç | 355 | 35.2% | 1.26 | 126.77% | -64.18% | 1664.23% |  |
| S014 | ETH 4h | Dış | 265 | 32.8% | 1.13 | 22.48% | -50.86% | -41.38% |  |
| S014 | XAUUSD 1d (GC=F) | İç | 32 | 43.8% | 0.91 | -5.12% | -17.12% | 36.39% |  |
| S014 | XAUUSD 1d (GC=F) | Dış | 19 | 47.4% | 1.86 | 28.70% | -26.45% | 82.42% | yetersiz örnek |
| S014 | Brent 1d (BZ=F) | İç | 30 | 50.0% | 1.45 | 29.87% | -40.38% | 15.83% |  |
| S014 | Brent 1d (BZ=F) | Dış | 31 | 48.4% | 1.02 | -3.27% | -32.79% | 18.61% |  |
| S014 | SPX500 1d (^GSPC) | İç | 25 | 40.0% | 1.75 | 24.22% | -17.26% | 46.92% | yetersiz örnek |
| S014 | SPX500 1d (^GSPC) | Dış | 22 | 31.8% | 0.84 | -6.21% | -21.77% | 53.69% | yetersiz örnek |
| S015 | BTC 1d | İç | 24 | 33.3% | 4.80 | 657.09% | -46.69% | 486.84% | yetersiz örnek |
| S015 | BTC 1d | Dış | 22 | 31.8% | 2.48 | 147.32% | -53.28% | 2.95% | yetersiz örnek |
| S015 | BTC 4h | İç | 160 | 25.0% | 1.70 | 473.10% | -55.73% | 486.84% |  |
| S015 | BTC 4h | Dış | 120 | 29.2% | 1.74 | 180.28% | -39.25% | 3.15% |  |
| S015 | ETH 1d | İç | 23 | 34.8% | 5.67 | 1173.66% | -71.65% | 1664.23% | yetersiz örnek |
| S015 | ETH 1d | Dış | 20 | 45.0% | 2.88 | 257.95% | -56.24% | -41.33% | yetersiz örnek |
| S015 | ETH 4h | İç | 159 | 27.7% | 1.85 | 885.37% | -47.33% | 1664.23% |  |
| S015 | ETH 4h | Dış | 127 | 26.8% | 1.70 | 322.92% | -47.54% | -41.38% |  |
| S015 | XAUUSD 1d (GC=F) | İç | 19 | 36.8% | 1.10 | 1.12% | -20.60% | 36.39% | yetersiz örnek |
| S015 | XAUUSD 1d (GC=F) | Dış | 8 | 50.0% | 5.91 | 102.56% | -25.15% | 82.42% | yetersiz örnek |
| S015 | Brent 1d (BZ=F) | İç | 13 | 53.8% | 5.67 | 222.20% | -51.98% | 15.83% | yetersiz örnek |
| S015 | Brent 1d (BZ=F) | Dış | 16 | 31.2% | 0.85 | -16.59% | -38.20% | 18.61% | yetersiz örnek |
| S015 | SPX500 1d (^GSPC) | İç | 18 | 27.8% | 1.54 | 14.04% | -28.29% | 46.92% | yetersiz örnek |
| S015 | SPX500 1d (^GSPC) | Dış | 9 | 44.4% | 2.29 | 18.17% | -17.80% | 53.69% | yetersiz örnek |
| S016 | BTC 1d | İç | 138 | 27.5% | 1.16 | -12.94% | -65.90% | 486.84% |  |
| S016 | BTC 1d | Dış | 96 | 39.6% | 1.43 | 68.86% | -54.21% | 2.95% |  |
| S016 | BTC 4h | İç | 723 | 31.4% | 1.04 | -36.18% | -80.48% | 486.84% |  |
| S016 | BTC 4h | Dış | 567 | 33.0% | 1.05 | -0.35% | -47.44% | 3.15% |  |
| S016 | ETH 1d | İç | 138 | 31.2% | 1.22 | -11.13% | -86.93% | 1664.23% |  |
| S016 | ETH 1d | Dış | 90 | 33.3% | 1.43 | 94.34% | -54.83% | -41.33% |  |
| S016 | ETH 4h | İç | 743 | 33.6% | 1.14 | 43.66% | -83.56% | 1664.23% |  |
| S016 | ETH 4h | Dış | 562 | 32.0% | 1.04 | -28.97% | -62.72% | -41.38% |  |
| S016 | XAUUSD 1d (GC=F) | İç | 88 | 31.8% | 0.84 | -17.34% | -28.54% | 36.39% |  |
| S016 | XAUUSD 1d (GC=F) | Dış | 67 | 35.8% | 1.07 | 0.23% | -31.65% | 82.42% |  |
| S016 | Brent 1d (BZ=F) | İç | 88 | 36.4% | 1.85 | 213.67% | -53.85% | 15.83% |  |
| S016 | Brent 1d (BZ=F) | Dış | 79 | 24.1% | 0.84 | -36.92% | -62.19% | 18.61% |  |
| S016 | SPX500 1d (^GSPC) | İç | 120 | 33.3% | 0.80 | -31.32% | -50.67% | 46.92% |  |
| S016 | SPX500 1d (^GSPC) | Dış | 88 | 30.7% | 0.75 | -22.26% | -31.21% | 53.69% |  |
| S017 | BTC 1d | İç | 123 | 18.7% | 1.27 | 10.91% | -87.15% | 486.84% |  |
| S017 | BTC 1d | Dış | 71 | 16.9% | 0.98 | -38.03% | -72.09% | 2.95% |  |
| S017 | BTC 4h | İç | 608 | 18.6% | 1.00 | -53.33% | -90.51% | 486.84% |  |
| S017 | BTC 4h | Dış | 405 | 20.0% | 1.01 | -21.31% | -66.09% | 3.15% |  |
| S017 | ETH 1d | İç | 86 | 22.1% | 1.74 | 278.48% | -82.72% | 1664.23% |  |
| S017 | ETH 1d | Dış | 69 | 30.4% | 2.38 | 629.67% | -31.89% | -41.33% |  |
| S017 | ETH 4h | İç | 517 | 23.8% | 1.26 | 188.49% | -60.99% | 1664.23% |  |
| S017 | ETH 4h | Dış | 434 | 19.6% | 0.99 | -44.50% | -70.66% | -41.38% |  |
| S017 | XAUUSD 1d (GC=F) | İç | 67 | 28.4% | 0.77 | -18.00% | -31.04% | 36.39% |  |
| S017 | XAUUSD 1d (GC=F) | Dış | 43 | 25.6% | 2.13 | 62.29% | -18.21% | 82.42% |  |
| S017 | Brent 1d (BZ=F) | İç | 61 | 34.4% | 1.23 | 14.28% | -67.35% | 15.83% |  |
| S017 | Brent 1d (BZ=F) | Dış | 65 | 24.6% | 1.06 | -9.56% | -45.93% | 18.61% |  |
| S017 | SPX500 1d (^GSPC) | İç | 42 | 35.7% | 1.57 | 28.58% | -13.89% | 46.92% |  |
| S017 | SPX500 1d (^GSPC) | Dış | 46 | 21.7% | 0.59 | -20.39% | -31.35% | 53.69% |  |
| S018 | BTC 1d | İç | 33 | 48.5% | 4.23 | 1147.52% | -47.17% | 486.84% |  |
| S018 | BTC 1d | Dış | 30 | 33.3% | 2.20 | 130.64% | -40.47% | 2.95% |  |
| S018 | BTC 4h | İç | 225 | 30.2% | 1.66 | 614.30% | -64.04% | 486.84% |  |
| S018 | BTC 4h | Dış | 182 | 31.9% | 1.18 | 32.13% | -51.94% | 3.15% |  |
| S018 | ETH 1d | İç | 34 | 32.4% | 2.46 | 211.67% | -71.84% | 1664.23% |  |
| S018 | ETH 1d | Dış | 26 | 46.2% | 2.49 | 274.48% | -47.86% | -41.33% | yetersiz örnek |
| S018 | ETH 4h | İç | 248 | 27.4% | 1.29 | 108.16% | -63.56% | 1664.23% |  |
| S018 | ETH 4h | Dış | 182 | 26.4% | 1.11 | -9.53% | -69.21% | -41.38% |  |
| S018 | XAUUSD 1d (GC=F) | İç | 26 | 26.9% | 0.91 | -6.43% | -22.73% | 36.39% | yetersiz örnek |
| S018 | XAUUSD 1d (GC=F) | Dış | 12 | 41.7% | 4.87 | 107.54% | -13.91% | 82.42% | yetersiz örnek |
| S018 | Brent 1d (BZ=F) | İç | 25 | 28.0% | 1.39 | 20.56% | -69.19% | 15.83% | yetersiz örnek |
| S018 | Brent 1d (BZ=F) | Dış | 13 | 53.8% | 3.44 | 71.50% | -23.63% | 18.61% | yetersiz örnek |
| S018 | SPX500 1d (^GSPC) | İç | 27 | 37.0% | 1.19 | 5.78% | -37.40% | 46.92% | yetersiz örnek |
| S018 | SPX500 1d (^GSPC) | Dış | 26 | 15.4% | 0.46 | -22.98% | -32.44% | 53.69% | yetersiz örnek |
| S019 | BTC 1d | İç | 79 | 34.2% | 2.46 | 916.26% | -40.50% | 486.84% |  |
| S019 | BTC 1d | Dış | 47 | 40.4% | 2.37 | 144.92% | -33.79% | 2.95% |  |
| S019 | BTC 4h | İç | 493 | 27.0% | 1.16 | 46.05% | -52.42% | 486.84% |  |
| S019 | BTC 4h | Dış | 339 | 28.9% | 1.18 | 50.28% | -57.26% | 3.15% |  |
| S019 | ETH 1d | İç | 74 | 28.4% | 1.55 | 84.34% | -70.65% | 1664.23% |  |
| S019 | ETH 1d | Dış | 60 | 33.3% | 2.10 | 361.48% | -47.43% | -41.33% |  |
| S019 | ETH 4h | İç | 442 | 29.4% | 1.30 | 220.81% | -61.72% | 1664.23% |  |
| S019 | ETH 4h | Dış | 369 | 27.1% | 1.31 | 179.46% | -54.08% | -41.38% |  |
| S019 | XAUUSD 1d (GC=F) | İç | 58 | 24.1% | 0.67 | -24.76% | -40.43% | 36.39% |  |
| S019 | XAUUSD 1d (GC=F) | Dış | 35 | 34.3% | 1.61 | 27.71% | -19.72% | 82.42% |  |
| S019 | Brent 1d (BZ=F) | İç | 45 | 35.6% | 1.96 | 80.25% | -49.94% | 15.83% |  |
| S019 | Brent 1d (BZ=F) | Dış | 51 | 29.4% | 1.19 | 5.06% | -53.57% | 18.61% |  |
| S019 | SPX500 1d (^GSPC) | İç | 46 | 34.8% | 1.06 | -0.74% | -34.70% | 46.92% |  |
| S019 | SPX500 1d (^GSPC) | Dış | 41 | 31.7% | 0.95 | -4.49% | -29.61% | 53.69% |  |
| S020 | BTC 1d | İç | 299 | 28.8% | 1.25 | 74.32% | -82.93% | 486.84% |  |
| S020 | BTC 1d | Dış | 228 | 29.8% | 1.13 | 1.67% | -68.68% | 2.95% |  |
| S020 | BTC 4h | İç | 1921 | 24.6% | 0.87 | -96.09% | -97.14% | 486.84% |  |
| S020 | BTC 4h | Dış | 1424 | 26.7% | 0.83 | -86.67% | -91.71% | 3.15% |  |
| S020 | ETH 1d | İç | 320 | 27.8% | 1.09 | -55.76% | -76.65% | 1664.23% |  |
| S020 | ETH 1d | Dış | 232 | 28.9% | 1.07 | -29.68% | -78.83% | -41.33% |  |
| S020 | ETH 4h | İç | 1861 | 29.1% | 1.08 | 30.22% | -74.00% | 1664.23% |  |
| S020 | ETH 4h | Dış | 1381 | 27.5% | 1.00 | -49.73% | -66.68% | -41.38% |  |
| S020 | XAUUSD 1d (GC=F) | İç | 205 | 29.8% | 0.74 | -37.42% | -47.08% | 36.39% |  |
| S020 | XAUUSD 1d (GC=F) | Dış | 152 | 34.2% | 1.20 | 21.88% | -27.36% | 82.42% |  |
| S020 | Brent 1d (BZ=F) | İç | 215 | 34.0% | 1.34 | 81.87% | -53.80% | 15.83% |  |
| S020 | Brent 1d (BZ=F) | Dış | 159 | 34.0% | 1.04 | -7.72% | -55.74% | 18.61% |  |
| S020 | SPX500 1d (^GSPC) | İç | 203 | 32.5% | 0.83 | -32.04% | -55.69% | 46.92% |  |
| S020 | SPX500 1d (^GSPC) | Dış | 162 | 31.5% | 0.85 | -16.72% | -22.01% | 53.69% |  |
| S021 | BTC 1d | İç | 24 | 29.2% | 3.50 | 314.96% | -53.65% | 486.84% | yetersiz örnek |
| S021 | BTC 1d | Dış | 22 | 45.5% | 4.45 | 295.00% | -33.21% | 2.95% | yetersiz örnek |
| S021 | BTC 4h | İç | 198 | 23.7% | 1.10 | -4.29% | -51.42% | 486.84% |  |
| S021 | BTC 4h | Dış | 125 | 26.4% | 1.22 | 22.31% | -50.75% | 3.15% |  |
| S021 | ETH 1d | İç | 23 | 39.1% | 2.78 | 279.54% | -57.26% | 1664.23% | yetersiz örnek |
| S021 | ETH 1d | Dış | 19 | 42.1% | 2.54 | 151.84% | -39.69% | -41.33% | yetersiz örnek |
| S021 | ETH 4h | İç | 192 | 22.4% | 1.03 | -44.90% | -68.22% | 1664.23% |  |
| S021 | ETH 4h | Dış | 172 | 21.5% | 0.72 | -73.23% | -86.62% | -41.38% |  |
| S021 | XAUUSD 1d (GC=F) | İç | 15 | 13.3% | 0.09 | -19.22% | -21.15% | 36.39% | yetersiz örnek |
| S021 | XAUUSD 1d (GC=F) | Dış | 13 | 30.8% | 1.97 | 21.47% | -19.71% | 82.42% | yetersiz örnek |
| S021 | Brent 1d (BZ=F) | İç | 16 | 31.2% | 1.65 | 27.80% | -42.78% | 15.83% | yetersiz örnek |
| S021 | Brent 1d (BZ=F) | Dış | 14 | 35.7% | 0.65 | -11.52% | -34.20% | 18.61% | yetersiz örnek |
| S021 | SPX500 1d (^GSPC) | İç | 10 | 30.0% | 1.27 | 3.44% | -15.50% | 46.92% | yetersiz örnek |
| S021 | SPX500 1d (^GSPC) | Dış | 7 | 14.3% | 0.39 | -7.04% | -14.04% | 53.69% | yetersiz örnek |
| S022 | BTC 1d | İç | 102 | 26.5% | 1.45 | 71.56% | -57.55% | 486.84% |  |
| S022 | BTC 1d | Dış | 74 | 33.8% | 2.03 | 140.90% | -32.73% | 2.95% |  |
| S022 | BTC 4h | İç | 660 | 25.2% | 1.01 | -32.15% | -77.06% | 486.84% |  |
| S022 | BTC 4h | Dış | 447 | 26.8% | 1.11 | 17.69% | -49.76% | 3.15% |  |
| S022 | ETH 1d | İç | 107 | 32.7% | 1.77 | 328.94% | -59.67% | 1664.23% |  |
| S022 | ETH 1d | Dış | 82 | 26.8% | 1.41 | 57.80% | -48.16% | -41.33% |  |
| S022 | ETH 4h | İç | 631 | 26.5% | 1.17 | 69.45% | -76.33% | 1664.23% |  |
| S022 | ETH 4h | Dış | 459 | 24.8% | 1.06 | -7.17% | -69.93% | -41.38% |  |
| S022 | XAUUSD 1d (GC=F) | İç | 64 | 32.8% | 1.11 | 3.93% | -18.99% | 36.39% |  |
| S022 | XAUUSD 1d (GC=F) | Dış | 45 | 40.0% | 1.63 | 23.74% | -15.69% | 82.42% |  |
| S022 | Brent 1d (BZ=F) | İç | 68 | 33.8% | 1.69 | 71.74% | -44.47% | 15.83% |  |
| S022 | Brent 1d (BZ=F) | Dış | 55 | 27.3% | 0.78 | -30.51% | -42.01% | 18.61% |  |
| S022 | SPX500 1d (^GSPC) | İç | 49 | 32.7% | 0.65 | -17.03% | -27.65% | 46.92% |  |
| S022 | SPX500 1d (^GSPC) | Dış | 32 | 46.9% | 1.38 | 7.23% | -7.93% | 53.69% |  |
| S023 | BTC 1d | İç | 27 | 51.9% | 5.88 | 1318.44% | -42.09% | 486.84% | yetersiz örnek |
| S023 | BTC 1d | Dış | 21 | 42.9% | 3.71 | 272.12% | -44.20% | 2.95% | yetersiz örnek |
| S023 | BTC 4h | İç | 198 | 20.2% | 1.19 | 7.78% | -76.79% | 486.84% |  |
| S023 | BTC 4h | Dış | 148 | 25.7% | 1.46 | 94.87% | -53.93% | 3.15% |  |
| S023 | ETH 1d | İç | 27 | 37.0% | 4.30 | 604.84% | -73.08% | 1664.23% | yetersiz örnek |
| S023 | ETH 1d | Dış | 19 | 47.4% | 4.51 | 576.54% | -42.06% | -41.33% | yetersiz örnek |
| S023 | ETH 4h | İç | 210 | 26.2% | 1.58 | 566.18% | -55.52% | 1664.23% |  |
| S023 | ETH 4h | Dış | 151 | 25.8% | 1.45 | 129.24% | -50.36% | -41.38% |  |
| S023 | XAUUSD 1d (GC=F) | İç | 24 | 33.3% | 0.86 | -6.75% | -24.41% | 36.39% | yetersiz örnek |
| S023 | XAUUSD 1d (GC=F) | Dış | 9 | 22.2% | 4.14 | 54.05% | -26.25% | 82.42% | yetersiz örnek |
| S023 | Brent 1d (BZ=F) | İç | 21 | 42.9% | 3.97 | 209.84% | -49.82% | 15.83% | yetersiz örnek |
| S023 | Brent 1d (BZ=F) | Dış | 18 | 33.3% | 0.93 | -13.92% | -41.79% | 18.61% | yetersiz örnek |
| S023 | SPX500 1d (^GSPC) | İç | 18 | 27.8% | 1.43 | 13.44% | -29.35% | 46.92% | yetersiz örnek |
| S023 | SPX500 1d (^GSPC) | Dış | 11 | 36.4% | 1.91 | 13.89% | -15.68% | 53.69% | yetersiz örnek |
| S024 | BTC 1d | İç | 7 | 42.9% | 13.17 | 881.15% | -53.14% | 486.84% | yetersiz örnek |
| S024 | BTC 1d | Dış | 5 | 40.0% | 7.30 | 94.04% | -36.50% | 2.95% | yetersiz örnek |
| S024 | BTC 4h | İç | 53 | 20.8% | 4.44 | 831.91% | -49.90% | 486.84% |  |
| S024 | BTC 4h | Dış | 38 | 26.3% | 3.93 | 493.69% | -32.36% | 3.15% |  |
| S024 | ETH 1d | İç | 8 | 37.5% | 23.17 | 1343.96% | -57.20% | 1664.23% | yetersiz örnek |
| S024 | ETH 1d | Dış | 10 | 10.0% | 0.34 | -48.00% | -74.01% | -41.33% | yetersiz örnek |
| S024 | ETH 4h | İç | 57 | 21.1% | 2.97 | 595.75% | -66.42% | 1664.23% |  |
| S024 | ETH 4h | Dış | 44 | 25.0% | 3.35 | 728.79% | -46.77% | -41.38% |  |
| S024 | XAUUSD 1d (GC=F) | İç | 6 | 33.3% | 1.75 | 6.31% | -23.18% | 36.39% | yetersiz örnek |
| S024 | XAUUSD 1d (GC=F) | Dış | 1 | 100.0% | ∞ | 86.09% | -33.90% | 82.42% | yetersiz örnek |
| S024 | Brent 1d (BZ=F) | İç | 6 | 50.0% | 3.24 | 32.50% | -34.32% | 15.83% | yetersiz örnek |
| S024 | Brent 1d (BZ=F) | Dış | 7 | 14.3% | 0.12 | -26.91% | -37.77% | 18.61% | yetersiz örnek |
| S024 | SPX500 1d (^GSPC) | İç | 8 | 25.0% | 1.75 | 12.35% | -28.52% | 46.92% | yetersiz örnek |
| S024 | SPX500 1d (^GSPC) | Dış | 4 | 0.0% | 0.00 | -10.63% | -25.57% | 53.69% | yetersiz örnek |
| S025 | BTC 1d | İç | 81 | 28.4% | 2.13 | 600.32% | -52.71% | 486.84% |  |
| S025 | BTC 1d | Dış | 60 | 28.3% | 1.82 | 133.88% | -45.93% | 2.95% |  |
| S025 | BTC 4h | İç | 491 | 24.6% | 1.23 | 125.29% | -60.10% | 486.84% |  |
| S025 | BTC 4h | Dış | 343 | 26.8% | 1.17 | 44.96% | -51.33% | 3.15% |  |
| S025 | ETH 1d | İç | 67 | 31.3% | 2.93 | 1981.09% | -67.26% | 1664.23% |  |
| S025 | ETH 1d | Dış | 51 | 31.4% | 2.24 | 453.88% | -59.28% | -41.33% |  |
| S025 | ETH 4h | İç | 482 | 27.4% | 1.28 | 254.72% | -75.33% | 1664.23% |  |
| S025 | ETH 4h | Dış | 384 | 26.0% | 1.03 | -36.98% | -78.81% | -41.38% |  |
| S025 | XAUUSD 1d (GC=F) | İç | 60 | 30.0% | 0.86 | -11.67% | -29.43% | 36.39% |  |
| S025 | XAUUSD 1d (GC=F) | Dış | 33 | 30.3% | 2.11 | 65.29% | -22.54% | 82.42% |  |
| S025 | Brent 1d (BZ=F) | İç | 56 | 28.6% | 1.31 | 18.14% | -67.91% | 15.83% |  |
| S025 | Brent 1d (BZ=F) | Dış | 55 | 25.5% | 0.73 | -44.68% | -58.91% | 18.61% |  |
| S025 | SPX500 1d (^GSPC) | İç | 46 | 39.1% | 1.70 | 41.69% | -20.65% | 46.92% |  |
| S025 | SPX500 1d (^GSPC) | Dış | 39 | 23.1% | 1.06 | -0.08% | -22.55% | 53.69% |  |
| S026 | BTC 1d | İç | 4 | 50.0% | 0.19 | -7.31% | -10.68% | 486.84% | yetersiz örnek |
| S026 | BTC 1d | Dış | 1 | 0.0% | 0.00 | -7.57% | -7.57% | 2.95% | yetersiz örnek |
| S026 | BTC 4h | İç | 15 | 26.7% | 0.29 | -9.04% | -10.62% | 486.84% | yetersiz örnek |
| S026 | BTC 4h | Dış | 12 | 50.0% | 1.52 | 1.19% | -2.16% | 3.15% | yetersiz örnek |
| S026 | ETH 1d | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S026 | ETH 1d | Dış | 3 | 0.0% | 0.00 | -2.55% | -2.55% | -41.33% | yetersiz örnek |
| S026 | ETH 4h | İç | 15 | 26.7% | 0.22 | -8.67% | -8.67% | 1664.23% | yetersiz örnek |
| S026 | ETH 4h | Dış | 14 | 35.7% | 1.53 | 2.38% | -2.58% | -41.38% | yetersiz örnek |
| S026 | XAUUSD 1d (GC=F) | İç | 1 | 0.0% | 0.00 | -0.70% | -0.72% | 36.39% | yetersiz örnek |
| S026 | XAUUSD 1d (GC=F) | Dış | 0 | - | - | 0.00% | 0.00% | 82.42% | yetersiz örnek |
| S026 | Brent 1d (BZ=F) | İç | 2 | 100.0% | ∞ | 2.67% | -1.66% | 15.83% | yetersiz örnek |
| S026 | Brent 1d (BZ=F) | Dış | 0 | - | - | 0.00% | 0.00% | 18.61% | yetersiz örnek |
| S026 | SPX500 1d (^GSPC) | İç | 0 | - | - | 0.00% | 0.00% | 46.92% | yetersiz örnek |
| S026 | SPX500 1d (^GSPC) | Dış | 1 | 100.0% | ∞ | 0.77% | 0.00% | 53.69% | yetersiz örnek |
| S027 | BTC 1d | İç | 54 | 37.0% | 2.62 | 702.16% | -56.12% | 486.84% |  |
| S027 | BTC 1d | Dış | 44 | 29.5% | 1.99 | 172.35% | -45.51% | 2.95% |  |
| S027 | BTC 4h | İç | 363 | 28.1% | 1.19 | 61.44% | -74.01% | 486.84% |  |
| S027 | BTC 4h | Dış | 282 | 29.8% | 1.16 | 30.63% | -59.24% | 3.15% |  |
| S027 | ETH 1d | İç | 54 | 33.3% | 2.51 | 660.19% | -71.14% | 1664.23% |  |
| S027 | ETH 1d | Dış | 43 | 34.9% | 1.92 | 233.71% | -66.70% | -41.33% |  |
| S027 | ETH 4h | İç | 357 | 30.0% | 1.24 | 119.51% | -72.20% | 1664.23% |  |
| S027 | ETH 4h | Dış | 293 | 25.9% | 1.08 | -14.65% | -78.26% | -41.38% |  |
| S027 | XAUUSD 1d (GC=F) | İç | 38 | 36.8% | 1.20 | 7.40% | -16.96% | 36.39% |  |
| S027 | XAUUSD 1d (GC=F) | Dış | 30 | 36.7% | 2.50 | 80.44% | -18.89% | 82.42% |  |
| S027 | Brent 1d (BZ=F) | İç | 35 | 37.1% | 2.72 | 232.96% | -45.75% | 15.83% |  |
| S027 | Brent 1d (BZ=F) | Dış | 34 | 29.4% | 0.88 | -28.20% | -53.57% | 18.61% |  |
| S027 | SPX500 1d (^GSPC) | İç | 33 | 42.4% | 0.97 | -3.92% | -40.72% | 46.92% |  |
| S027 | SPX500 1d (^GSPC) | Dış | 24 | 25.0% | 1.04 | -0.97% | -25.00% | 53.69% | yetersiz örnek |
| S028 | BTC 1d | İç | 33 | 42.4% | 0.73 | -30.53% | -37.34% | 486.84% |  |
| S028 | BTC 1d | Dış | 26 | 46.2% | 1.02 | -5.60% | -35.34% | 2.95% | yetersiz örnek |
| S028 | BTC 4h | İç | 174 | 47.7% | 1.24 | 63.50% | -51.16% | 486.84% |  |
| S028 | BTC 4h | Dış | 180 | 48.9% | 1.06 | 2.13% | -44.21% | 3.15% |  |
| S028 | ETH 1d | İç | 30 | 56.7% | 0.97 | -21.86% | -47.86% | 1664.23% |  |
| S028 | ETH 1d | Dış | 22 | 68.2% | 3.07 | 184.84% | -29.21% | -41.33% | yetersiz örnek |
| S028 | ETH 4h | İç | 183 | 48.6% | 1.08 | 2.02% | -66.55% | 1664.23% |  |
| S028 | ETH 4h | Dış | 154 | 48.7% | 1.16 | 26.08% | -38.82% | -41.38% |  |
| S028 | XAUUSD 1d (GC=F) | İç | 28 | 46.4% | 1.26 | 6.44% | -24.93% | 36.39% | yetersiz örnek |
| S028 | XAUUSD 1d (GC=F) | Dış | 19 | 68.4% | 3.01 | 37.85% | -12.32% | 82.42% | yetersiz örnek |
| S028 | Brent 1d (BZ=F) | İç | 26 | 65.4% | 1.58 | 31.73% | -40.95% | 15.83% | yetersiz örnek |
| S028 | Brent 1d (BZ=F) | Dış | 25 | 48.0% | 0.72 | -20.50% | -40.37% | 18.61% | yetersiz örnek |
| S028 | SPX500 1d (^GSPC) | İç | 28 | 39.3% | 0.69 | -18.98% | -23.55% | 46.92% | yetersiz örnek |
| S028 | SPX500 1d (^GSPC) | Dış | 22 | 50.0% | 1.16 | 2.90% | -13.90% | 53.69% | yetersiz örnek |
| S029 | BTC 1d | İç | 49 | 30.6% | 2.74 | 677.81% | -55.54% | 486.84% |  |
| S029 | BTC 1d | Dış | 40 | 32.5% | 1.79 | 101.03% | -47.85% | 2.95% |  |
| S029 | BTC 4h | İç | 359 | 21.7% | 0.87 | -77.69% | -87.84% | 486.84% |  |
| S029 | BTC 4h | Dış | 241 | 26.1% | 1.39 | 146.35% | -47.63% | 3.15% |  |
| S029 | ETH 1d | İç | 49 | 32.7% | 2.84 | 513.93% | -72.80% | 1664.23% |  |
| S029 | ETH 1d | Dış | 36 | 27.8% | 1.58 | 59.52% | -58.54% | -41.33% |  |
| S029 | ETH 4h | İç | 346 | 27.7% | 0.99 | -67.82% | -93.68% | 1664.23% |  |
| S029 | ETH 4h | Dış | 261 | 28.4% | 1.29 | 119.58% | -63.63% | -41.38% |  |
| S029 | XAUUSD 1d (GC=F) | İç | 45 | 22.2% | 0.74 | -18.17% | -30.05% | 36.39% |  |
| S029 | XAUUSD 1d (GC=F) | Dış | 22 | 31.8% | 2.57 | 62.46% | -25.64% | 82.42% | yetersiz örnek |
| S029 | Brent 1d (BZ=F) | İç | 34 | 35.3% | 2.14 | 115.66% | -51.91% | 15.83% |  |
| S029 | Brent 1d (BZ=F) | Dış | 43 | 27.9% | 0.71 | -46.62% | -63.33% | 18.61% |  |
| S029 | SPX500 1d (^GSPC) | İç | 36 | 30.6% | 0.76 | -19.48% | -27.04% | 46.92% |  |
| S029 | SPX500 1d (^GSPC) | Dış | 20 | 30.0% | 1.19 | 3.22% | -19.75% | 53.69% | yetersiz örnek |
| S030 | BTC 1d | İç | 28 | 21.4% | 2.03 | 97.46% | -55.59% | 486.84% | yetersiz örnek |
| S030 | BTC 1d | Dış | 17 | 58.8% | 8.07 | 544.60% | -33.23% | 2.95% | yetersiz örnek |
| S030 | BTC 4h | İç | 186 | 25.8% | 1.68 | 399.34% | -47.12% | 486.84% |  |
| S030 | BTC 4h | Dış | 146 | 25.3% | 1.65 | 169.98% | -42.46% | 3.15% |  |
| S030 | ETH 1d | İç | 25 | 36.0% | 6.09 | 960.86% | -66.14% | 1664.23% | yetersiz örnek |
| S030 | ETH 1d | Dış | 25 | 32.0% | 3.04 | 352.26% | -47.81% | -41.33% | yetersiz örnek |
| S030 | ETH 4h | İç | 220 | 22.7% | 1.00 | -59.26% | -84.27% | 1664.23% |  |
| S030 | ETH 4h | Dış | 151 | 26.5% | 1.52 | 169.29% | -52.94% | -41.38% |  |
| S030 | XAUUSD 1d (GC=F) | İç | 28 | 25.0% | 0.72 | -11.40% | -31.73% | 36.39% | yetersiz örnek |
| S030 | XAUUSD 1d (GC=F) | Dış | 12 | 41.7% | 5.89 | 121.98% | -21.38% | 82.42% | yetersiz örnek |
| S030 | Brent 1d (BZ=F) | İç | 21 | 33.3% | 1.66 | 31.55% | -62.54% | 15.83% | yetersiz örnek |
| S030 | Brent 1d (BZ=F) | Dış | 17 | 17.6% | 0.19 | -40.22% | -45.71% | 18.61% | yetersiz örnek |
| S030 | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 1.71 | 16.36% | -27.95% | 46.92% | yetersiz örnek |
| S030 | SPX500 1d (^GSPC) | Dış | 19 | 26.3% | 1.12 | 1.35% | -19.56% | 53.69% | yetersiz örnek |
| S031 | BTC 1d | İç | 47 | 34.0% | 2.60 | 736.35% | -52.68% | 486.84% |  |
| S031 | BTC 1d | Dış | 42 | 28.6% | 2.29 | 240.83% | -40.76% | 2.95% |  |
| S031 | BTC 4h | İç | 322 | 26.4% | 1.40 | 296.97% | -68.31% | 486.84% |  |
| S031 | BTC 4h | Dış | 258 | 27.1% | 1.14 | 19.02% | -61.77% | 3.15% |  |
| S031 | ETH 1d | İç | 45 | 42.2% | 3.19 | 1473.18% | -59.05% | 1664.23% |  |
| S031 | ETH 1d | Dış | 36 | 33.3% | 2.35 | 417.55% | -65.87% | -41.33% |  |
| S031 | ETH 4h | İç | 326 | 28.2% | 1.33 | 217.03% | -67.12% | 1664.23% |  |
| S031 | ETH 4h | Dış | 284 | 24.3% | 1.06 | -31.80% | -80.02% | -41.38% |  |
| S031 | XAUUSD 1d (GC=F) | İç | 33 | 30.3% | 1.10 | 1.74% | -24.80% | 36.39% |  |
| S031 | XAUUSD 1d (GC=F) | Dış | 20 | 35.0% | 3.05 | 83.01% | -18.69% | 82.42% | yetersiz örnek |
| S031 | Brent 1d (BZ=F) | İç | 40 | 27.5% | 1.61 | 51.57% | -71.16% | 15.83% |  |
| S031 | Brent 1d (BZ=F) | Dış | 29 | 37.9% | 1.19 | 2.20% | -37.83% | 18.61% | yetersiz örnek |
| S031 | SPX500 1d (^GSPC) | İç | 30 | 40.0% | 1.87 | 41.34% | -21.71% | 46.92% |  |
| S031 | SPX500 1d (^GSPC) | Dış | 25 | 36.0% | 1.95 | 27.83% | -13.44% | 53.69% | yetersiz örnek |
| S032 | BTC 1d | İç | 4 | 50.0% | 0.19 | -7.31% | -10.68% | 486.84% | yetersiz örnek |
| S032 | BTC 1d | Dış | 1 | 0.0% | 0.00 | -7.57% | -7.57% | 2.95% | yetersiz örnek |
| S032 | BTC 4h | İç | 15 | 26.7% | 0.29 | -9.04% | -10.62% | 486.84% | yetersiz örnek |
| S032 | BTC 4h | Dış | 12 | 50.0% | 1.52 | 1.19% | -2.16% | 3.15% | yetersiz örnek |
| S032 | ETH 1d | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S032 | ETH 1d | Dış | 3 | 0.0% | 0.00 | -2.55% | -2.55% | -41.33% | yetersiz örnek |
| S032 | ETH 4h | İç | 15 | 26.7% | 0.22 | -8.67% | -8.67% | 1664.23% | yetersiz örnek |
| S032 | ETH 4h | Dış | 14 | 35.7% | 1.53 | 2.38% | -2.58% | -41.38% | yetersiz örnek |
| S032 | XAUUSD 1d (GC=F) | İç | 1 | 0.0% | 0.00 | -0.70% | -0.72% | 36.39% | yetersiz örnek |
| S032 | XAUUSD 1d (GC=F) | Dış | 0 | - | - | 0.00% | 0.00% | 82.42% | yetersiz örnek |
| S032 | Brent 1d (BZ=F) | İç | 2 | 100.0% | ∞ | 2.67% | -1.66% | 15.83% | yetersiz örnek |
| S032 | Brent 1d (BZ=F) | Dış | 0 | - | - | 0.00% | 0.00% | 18.61% | yetersiz örnek |
| S032 | SPX500 1d (^GSPC) | İç | 0 | - | - | 0.00% | 0.00% | 46.92% | yetersiz örnek |
| S032 | SPX500 1d (^GSPC) | Dış | 1 | 100.0% | ∞ | 0.77% | 0.00% | 53.69% | yetersiz örnek |
| S033 | BTC 1d | İç | 18 | 38.9% | 1.80 | 72.85% | -44.70% | 486.84% | yetersiz örnek |
| S033 | BTC 1d | Dış | 13 | 23.1% | 0.70 | -26.54% | -42.56% | 2.95% | yetersiz örnek |
| S033 | BTC 4h | İç | 91 | 37.4% | 1.29 | 55.75% | -42.67% | 486.84% |  |
| S033 | BTC 4h | Dış | 83 | 33.7% | 1.14 | 14.21% | -36.73% | 3.15% |  |
| S033 | ETH 1d | İç | 15 | 26.7% | 1.27 | -8.98% | -57.71% | 1664.23% | yetersiz örnek |
| S033 | ETH 1d | Dış | 12 | 25.0% | 0.63 | -37.43% | -40.36% | -41.33% | yetersiz örnek |
| S033 | ETH 4h | İç | 99 | 40.4% | 1.62 | 346.63% | -40.20% | 1664.23% |  |
| S033 | ETH 4h | Dış | 70 | 35.7% | 1.39 | 64.32% | -45.44% | -41.38% |  |
| S033 | XAUUSD 1d (GC=F) | İç | 10 | 30.0% | 1.79 | 15.21% | -13.60% | 36.39% | yetersiz örnek |
| S033 | XAUUSD 1d (GC=F) | Dış | 4 | 75.0% | 2.70 | 14.66% | -15.74% | 82.42% | yetersiz örnek |
| S033 | Brent 1d (BZ=F) | İç | 12 | 33.3% | 1.18 | 2.52% | -31.36% | 15.83% | yetersiz örnek |
| S033 | Brent 1d (BZ=F) | Dış | 9 | 22.2% | 0.52 | -24.12% | -31.12% | 18.61% | yetersiz örnek |
| S033 | SPX500 1d (^GSPC) | İç | 14 | 28.6% | 1.09 | 0.64% | -24.12% | 46.92% | yetersiz örnek |
| S033 | SPX500 1d (^GSPC) | Dış | 9 | 22.2% | 1.41 | 5.48% | -15.18% | 53.69% | yetersiz örnek |
| S034 | BTC 1d | İç | 1 | 0.0% | 0.00 | -5.53% | -5.53% | 486.84% | yetersiz örnek |
| S034 | BTC 1d | Dış | 3 | 33.3% | 2.22 | 14.65% | -16.97% | 2.95% | yetersiz örnek |
| S034 | BTC 4h | İç | 24 | 50.0% | 2.26 | 84.97% | -23.96% | 486.84% | yetersiz örnek |
| S034 | BTC 4h | Dış | 15 | 33.3% | 1.78 | 20.10% | -13.68% | 3.15% | yetersiz örnek |
| S034 | ETH 1d | İç | 2 | 50.0% | 5.09 | 34.50% | -24.26% | 1664.23% | yetersiz örnek |
| S034 | ETH 1d | Dış | 0 | - | - | 0.00% | 0.00% | -41.33% | yetersiz örnek |
| S034 | ETH 4h | İç | 18 | 38.9% | 2.08 | 59.74% | -33.07% | 1664.23% | yetersiz örnek |
| S034 | ETH 4h | Dış | 14 | 28.6% | 1.03 | -2.65% | -22.81% | -41.38% | yetersiz örnek |
| S034 | XAUUSD 1d (GC=F) | İç | 1 | 0.0% | 0.00 | -2.68% | -4.16% | 36.39% | yetersiz örnek |
| S034 | XAUUSD 1d (GC=F) | Dış | 1 | 0.0% | 0.00 | -8.87% | -15.74% | 82.42% | yetersiz örnek |
| S034 | Brent 1d (BZ=F) | İç | 3 | 66.7% | 3.43 | 24.66% | -15.70% | 15.83% | yetersiz örnek |
| S034 | Brent 1d (BZ=F) | Dış | 2 | 50.0% | 2.62 | 9.10% | -8.90% | 18.61% | yetersiz örnek |
| S034 | SPX500 1d (^GSPC) | İç | 2 | 0.0% | 0.00 | -8.71% | -9.64% | 46.92% | yetersiz örnek |
| S034 | SPX500 1d (^GSPC) | Dış | 0 | - | - | 0.00% | 0.00% | 53.69% | yetersiz örnek |
| S035 | BTC 1d | İç | 131 | 27.5% | 1.35 | 60.69% | -73.20% | 486.84% |  |
| S035 | BTC 1d | Dış | 94 | 39.4% | 1.63 | 105.64% | -31.35% | 2.95% |  |
| S035 | BTC 4h | İç | 855 | 26.2% | 1.06 | 2.59% | -69.54% | 486.84% |  |
| S035 | BTC 4h | Dış | 620 | 26.9% | 1.04 | -5.60% | -54.82% | 3.15% |  |
| S035 | ETH 1d | İç | 134 | 34.3% | 1.41 | 106.38% | -50.37% | 1664.23% |  |
| S035 | ETH 1d | Dış | 104 | 26.0% | 1.49 | 79.91% | -50.60% | -41.33% |  |
| S035 | ETH 4h | İç | 835 | 27.8% | 1.18 | 160.09% | -52.28% | 1664.23% |  |
| S035 | ETH 4h | Dış | 708 | 25.1% | 1.10 | 25.23% | -59.83% | -41.38% |  |
| S035 | XAUUSD 1d (GC=F) | İç | 93 | 37.6% | 1.26 | 15.56% | -15.91% | 36.39% |  |
| S035 | XAUUSD 1d (GC=F) | Dış | 78 | 42.3% | 1.04 | 0.53% | -27.62% | 82.42% |  |
| S035 | Brent 1d (BZ=F) | İç | 91 | 34.1% | 2.16 | 161.60% | -35.89% | 15.83% |  |
| S035 | Brent 1d (BZ=F) | Dış | 82 | 28.0% | 1.08 | -3.98% | -40.45% | 18.61% |  |
| S035 | SPX500 1d (^GSPC) | İç | 103 | 30.1% | 0.87 | -11.31% | -24.49% | 46.92% |  |
| S035 | SPX500 1d (^GSPC) | Dış | 81 | 33.3% | 0.65 | -18.13% | -22.70% | 53.69% |  |
| S036 | BTC 1d | İç | 65 | 26.2% | 3.13 | 588.92% | -42.86% | 486.84% |  |
| S036 | BTC 1d | Dış | 48 | 20.8% | 1.75 | 44.61% | -46.09% | 2.95% |  |
| S036 | BTC 4h | İç | 427 | 22.0% | 1.03 | -23.05% | -81.11% | 486.84% |  |
| S036 | BTC 4h | Dış | 306 | 27.1% | 1.55 | 194.58% | -32.51% | 3.15% |  |
| S036 | ETH 1d | İç | 64 | 23.4% | 1.40 | 12.63% | -76.82% | 1664.23% |  |
| S036 | ETH 1d | Dış | 40 | 25.0% | 2.18 | 143.17% | -41.95% | -41.33% |  |
| S036 | ETH 4h | İç | 427 | 23.9% | 1.45 | 356.75% | -52.36% | 1664.23% |  |
| S036 | ETH 4h | Dış | 365 | 21.4% | 1.43 | 232.53% | -43.48% | -41.38% |  |
| S036 | XAUUSD 1d (GC=F) | İç | 55 | 16.4% | 0.34 | -30.32% | -35.27% | 36.39% |  |
| S036 | XAUUSD 1d (GC=F) | Dış | 37 | 21.6% | 1.18 | 4.15% | -22.23% | 82.42% |  |
| S036 | Brent 1d (BZ=F) | İç | 55 | 20.0% | 1.17 | -7.01% | -72.02% | 15.83% |  |
| S036 | Brent 1d (BZ=F) | Dış | 50 | 26.0% | 0.83 | -14.98% | -40.74% | 18.61% |  |
| S036 | SPX500 1d (^GSPC) | İç | 62 | 24.2% | 0.60 | -24.52% | -45.94% | 46.92% |  |
| S036 | SPX500 1d (^GSPC) | Dış | 34 | 35.3% | 1.25 | 5.77% | -11.89% | 53.69% |  |
| S037 | BTC 1d | İç | 27 | 48.1% | 4.85 | 748.01% | -39.50% | 486.84% | yetersiz örnek |
| S037 | BTC 1d | Dış | 27 | 37.0% | 2.47 | 185.89% | -44.12% | 2.95% | yetersiz örnek |
| S037 | BTC 4h | İç | 193 | 26.4% | 1.66 | 447.24% | -45.69% | 486.84% |  |
| S037 | BTC 4h | Dış | 164 | 29.9% | 1.47 | 125.03% | -40.55% | 3.15% |  |
| S037 | ETH 1d | İç | 33 | 39.4% | 2.97 | 390.80% | -67.59% | 1664.23% |  |
| S037 | ETH 1d | Dış | 22 | 36.4% | 3.03 | 274.99% | -49.78% | -41.33% | yetersiz örnek |
| S037 | ETH 4h | İç | 206 | 28.6% | 1.50 | 345.59% | -58.71% | 1664.23% |  |
| S037 | ETH 4h | Dış | 171 | 27.5% | 1.35 | 93.46% | -55.37% | -41.38% |  |
| S037 | XAUUSD 1d (GC=F) | İç | 25 | 28.0% | 1.08 | 0.99% | -27.27% | 36.39% | yetersiz örnek |
| S037 | XAUUSD 1d (GC=F) | Dış | 13 | 61.5% | 9.03 | 117.41% | -17.71% | 82.42% | yetersiz örnek |
| S037 | Brent 1d (BZ=F) | İç | 21 | 42.9% | 3.82 | 168.69% | -47.18% | 15.83% | yetersiz örnek |
| S037 | Brent 1d (BZ=F) | Dış | 19 | 31.6% | 1.01 | -10.31% | -47.20% | 18.61% | yetersiz örnek |
| S037 | SPX500 1d (^GSPC) | İç | 23 | 30.4% | 0.93 | -5.83% | -36.60% | 46.92% | yetersiz örnek |
| S037 | SPX500 1d (^GSPC) | Dış | 15 | 33.3% | 1.37 | 6.76% | -19.24% | 53.69% | yetersiz örnek |
| S038 | BTC 1d | İç | 262 | 23.7% | 1.42 | 233.90% | -55.16% | 486.84% |  |
| S038 | BTC 1d | Dış | 188 | 29.8% | 1.36 | 79.92% | -50.75% | 2.95% |  |
| S038 | BTC 4h | İç | 1631 | 22.5% | 0.91 | -89.29% | -94.67% | 486.84% |  |
| S038 | BTC 4h | Dış | 1164 | 22.8% | 0.87 | -76.96% | -85.23% | 3.15% |  |
| S038 | ETH 1d | İç | 287 | 25.8% | 1.23 | 48.77% | -74.16% | 1664.23% |  |
| S038 | ETH 1d | Dış | 186 | 27.4% | 1.31 | 79.52% | -53.89% | -41.33% |  |
| S038 | ETH 4h | İç | 1640 | 26.0% | 1.08 | -6.59% | -89.27% | 1664.23% |  |
| S038 | ETH 4h | Dış | 1230 | 24.6% | 0.95 | -69.83% | -82.34% | -41.38% |  |
| S038 | XAUUSD 1d (GC=F) | İç | 188 | 27.1% | 0.71 | -37.34% | -47.52% | 36.39% |  |
| S038 | XAUUSD 1d (GC=F) | Dış | 138 | 27.5% | 1.00 | -5.89% | -35.57% | 82.42% |  |
| S038 | Brent 1d (BZ=F) | İç | 166 | 33.1% | 1.76 | 224.44% | -45.76% | 15.83% |  |
| S038 | Brent 1d (BZ=F) | Dış | 152 | 30.3% | 1.03 | -12.40% | -49.83% | 18.61% |  |
| S038 | SPX500 1d (^GSPC) | İç | 176 | 28.4% | 0.70 | -46.06% | -64.74% | 46.92% |  |
| S038 | SPX500 1d (^GSPC) | Dış | 144 | 30.6% | 0.82 | -19.41% | -25.29% | 53.69% |  |
| S039 | BTC 1d | İç | 67 | 31.3% | 1.72 | 285.93% | -57.83% | 486.84% |  |
| S039 | BTC 1d | Dış | 44 | 36.4% | 1.96 | 156.32% | -40.82% | 2.95% |  |
| S039 | BTC 4h | İç | 391 | 29.2% | 1.28 | 187.62% | -72.24% | 486.84% |  |
| S039 | BTC 4h | Dış | 287 | 33.1% | 1.18 | 46.40% | -52.18% | 3.15% |  |
| S039 | ETH 1d | İç | 63 | 36.5% | 2.37 | 1173.77% | -55.77% | 1664.23% |  |
| S039 | ETH 1d | Dış | 48 | 35.4% | 1.41 | 48.05% | -55.37% | -41.33% |  |
| S039 | ETH 4h | İç | 383 | 31.3% | 1.36 | 402.97% | -78.44% | 1664.23% |  |
| S039 | ETH 4h | Dış | 281 | 29.2% | 1.29 | 133.16% | -70.55% | -41.38% |  |
| S039 | XAUUSD 1d (GC=F) | İç | 49 | 24.5% | 0.57 | -31.04% | -38.35% | 36.39% |  |
| S039 | XAUUSD 1d (GC=F) | Dış | 41 | 26.8% | 0.94 | -9.96% | -36.77% | 82.42% |  |
| S039 | Brent 1d (BZ=F) | İç | 48 | 29.2% | 1.37 | 11.65% | -73.12% | 15.83% |  |
| S039 | Brent 1d (BZ=F) | Dış | 29 | 44.8% | 1.33 | 9.61% | -38.57% | 18.61% | yetersiz örnek |
| S039 | SPX500 1d (^GSPC) | İç | 45 | 46.7% | 2.03 | 55.83% | -20.71% | 46.92% |  |
| S039 | SPX500 1d (^GSPC) | Dış | 43 | 27.9% | 0.69 | -19.34% | -31.54% | 53.69% |  |
| S040 | BTC 1d | İç | 0 | - | - | 0.00% | 0.00% | 486.84% | yetersiz örnek |
| S040 | BTC 1d | Dış | 0 | - | - | 0.00% | 0.00% | 2.95% | yetersiz örnek |
| S040 | BTC 4h | İç | 0 | - | - | 0.00% | 0.00% | 486.84% | yetersiz örnek |
| S040 | BTC 4h | Dış | 0 | - | - | 0.00% | 0.00% | 3.15% | yetersiz örnek |
| S040 | ETH 1d | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S040 | ETH 1d | Dış | 0 | - | - | 0.00% | 0.00% | -41.33% | yetersiz örnek |
| S040 | ETH 4h | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S040 | ETH 4h | Dış | 0 | - | - | 0.00% | 0.00% | -41.38% | yetersiz örnek |
| S040 | XAUUSD 1d (GC=F) | İç | 0 | - | - | 0.00% | 0.00% | 36.39% | yetersiz örnek |
| S040 | XAUUSD 1d (GC=F) | Dış | 0 | - | - | 0.00% | 0.00% | 82.42% | yetersiz örnek |
| S040 | Brent 1d (BZ=F) | İç | 0 | - | - | 0.00% | 0.00% | 15.83% | yetersiz örnek |
| S040 | Brent 1d (BZ=F) | Dış | 0 | - | - | 0.00% | 0.00% | 18.61% | yetersiz örnek |
| S040 | SPX500 1d (^GSPC) | İç | 0 | - | - | 0.00% | 0.00% | 46.92% | yetersiz örnek |
| S040 | SPX500 1d (^GSPC) | Dış | 1 | 0.0% | 0.00 | -1.70% | -4.25% | 53.69% | yetersiz örnek |
| S041 | BTC 1d | İç | 199 | 29.6% | 1.56 | 247.99% | -63.49% | 486.84% |  |
| S041 | BTC 1d | Dış | 144 | 34.0% | 1.55 | 118.13% | -38.89% | 2.95% |  |
| S041 | BTC 4h | İç | 1297 | 26.0% | 0.95 | -67.97% | -88.35% | 486.84% |  |
| S041 | BTC 4h | Dış | 921 | 26.9% | 0.93 | -49.08% | -73.90% | 3.15% |  |
| S041 | ETH 1d | İç | 211 | 25.6% | 1.33 | 85.97% | -69.33% | 1664.23% |  |
| S041 | ETH 1d | Dış | 152 | 27.6% | 1.52 | 159.06% | -51.32% | -41.33% |  |
| S041 | ETH 4h | İç | 1224 | 28.8% | 1.08 | 20.36% | -61.02% | 1664.23% |  |
| S041 | ETH 4h | Dış | 937 | 25.3% | 1.05 | -11.36% | -66.79% | -41.38% |  |
| S041 | XAUUSD 1d (GC=F) | İç | 138 | 29.0% | 0.79 | -20.67% | -32.73% | 36.39% |  |
| S041 | XAUUSD 1d (GC=F) | Dış | 100 | 37.0% | 1.34 | 23.54% | -21.66% | 82.42% |  |
| S041 | Brent 1d (BZ=F) | İç | 133 | 43.6% | 2.39 | 406.03% | -30.93% | 15.83% |  |
| S041 | Brent 1d (BZ=F) | Dış | 109 | 33.9% | 1.08 | 0.81% | -43.36% | 18.61% |  |
| S041 | SPX500 1d (^GSPC) | İç | 144 | 35.4% | 0.89 | -15.97% | -41.58% | 46.92% |  |
| S041 | SPX500 1d (^GSPC) | Dış | 105 | 35.2% | 0.65 | -23.84% | -31.00% | 53.69% |  |
| S042 | BTC 1d | İç | 33 | 48.5% | 4.23 | 1147.52% | -47.17% | 486.84% |  |
| S042 | BTC 1d | Dış | 30 | 33.3% | 2.20 | 130.64% | -40.47% | 2.95% |  |
| S042 | BTC 4h | İç | 225 | 30.2% | 1.66 | 614.30% | -64.04% | 486.84% |  |
| S042 | BTC 4h | Dış | 182 | 31.9% | 1.18 | 32.13% | -51.94% | 3.15% |  |
| S042 | ETH 1d | İç | 34 | 32.4% | 2.46 | 211.67% | -71.84% | 1664.23% |  |
| S042 | ETH 1d | Dış | 26 | 46.2% | 2.49 | 274.48% | -47.86% | -41.33% | yetersiz örnek |
| S042 | ETH 4h | İç | 248 | 27.4% | 1.29 | 108.16% | -63.56% | 1664.23% |  |
| S042 | ETH 4h | Dış | 182 | 26.4% | 1.11 | -9.53% | -69.21% | -41.38% |  |
| S042 | XAUUSD 1d (GC=F) | İç | 26 | 26.9% | 0.91 | -6.43% | -22.73% | 36.39% | yetersiz örnek |
| S042 | XAUUSD 1d (GC=F) | Dış | 12 | 41.7% | 4.87 | 107.54% | -13.91% | 82.42% | yetersiz örnek |
| S042 | Brent 1d (BZ=F) | İç | 25 | 28.0% | 1.39 | 20.56% | -69.19% | 15.83% | yetersiz örnek |
| S042 | Brent 1d (BZ=F) | Dış | 13 | 53.8% | 3.44 | 71.50% | -23.63% | 18.61% | yetersiz örnek |
| S042 | SPX500 1d (^GSPC) | İç | 27 | 37.0% | 1.19 | 5.78% | -37.40% | 46.92% | yetersiz örnek |
| S042 | SPX500 1d (^GSPC) | Dış | 26 | 15.4% | 0.46 | -22.98% | -32.44% | 53.69% | yetersiz örnek |
| S043 | BTC 1d | İç | 97 | 22.7% | 2.54 | 1078.54% | -45.76% | 486.84% |  |
| S043 | BTC 1d | Dış | 89 | 20.2% | 1.86 | 157.54% | -45.30% | 2.95% |  |
| S043 | BTC 4h | İç | 685 | 18.8% | 1.29 | 191.20% | -64.10% | 486.84% |  |
| S043 | BTC 4h | Dış | 518 | 22.2% | 1.16 | 39.80% | -51.86% | 3.15% |  |
| S043 | ETH 1d | İç | 121 | 22.3% | 2.16 | 562.55% | -69.41% | 1664.23% |  |
| S043 | ETH 1d | Dış | 75 | 24.0% | 1.98 | 304.69% | -63.17% | -41.33% |  |
| S043 | ETH 4h | İç | 724 | 21.1% | 1.35 | 452.72% | -58.01% | 1664.23% |  |
| S043 | ETH 4h | Dış | 604 | 19.2% | 1.07 | -19.07% | -74.69% | -41.38% |  |
| S043 | XAUUSD 1d (GC=F) | İç | 78 | 21.8% | 0.71 | -22.50% | -37.81% | 36.39% |  |
| S043 | XAUUSD 1d (GC=F) | Dış | 61 | 18.0% | 2.07 | 62.21% | -17.85% | 82.42% |  |
| S043 | Brent 1d (BZ=F) | İç | 97 | 20.6% | 1.21 | -6.70% | -75.22% | 15.83% |  |
| S043 | Brent 1d (BZ=F) | Dış | 84 | 21.4% | 1.05 | -8.89% | -55.91% | 18.61% |  |
| S043 | SPX500 1d (^GSPC) | İç | 94 | 31.9% | 1.13 | 6.70% | -32.98% | 46.92% |  |
| S043 | SPX500 1d (^GSPC) | Dış | 57 | 29.8% | 1.09 | 1.30% | -18.10% | 53.69% |  |
| S044 | BTC 1d | İç | 16 | 50.0% | 0.96 | -4.28% | -21.67% | 486.84% | yetersiz örnek |
| S044 | BTC 1d | Dış | 12 | 58.3% | 1.20 | 2.51% | -17.71% | 2.95% | yetersiz örnek |
| S044 | BTC 4h | İç | 108 | 52.8% | 0.71 | -41.94% | -49.48% | 486.84% |  |
| S044 | BTC 4h | Dış | 76 | 63.2% | 0.88 | -9.76% | -20.44% | 3.15% |  |
| S044 | ETH 1d | İç | 23 | 56.5% | 1.15 | 2.59% | -24.94% | 1664.23% | yetersiz örnek |
| S044 | ETH 1d | Dış | 8 | 62.5% | 1.59 | 6.87% | -22.93% | -41.33% | yetersiz örnek |
| S044 | ETH 4h | İç | 100 | 56.0% | 1.13 | 7.81% | -30.87% | 1664.23% |  |
| S044 | ETH 4h | Dış | 79 | 50.6% | 0.85 | -17.50% | -34.73% | -41.38% |  |
| S044 | XAUUSD 1d (GC=F) | İç | 22 | 59.1% | 1.97 | 15.81% | -7.44% | 36.39% | yetersiz örnek |
| S044 | XAUUSD 1d (GC=F) | Dış | 17 | 52.9% | 0.75 | -5.58% | -14.51% | 82.42% | yetersiz örnek |
| S044 | Brent 1d (BZ=F) | İç | 14 | 50.0% | 0.89 | -4.11% | -13.67% | 15.83% | yetersiz örnek |
| S044 | Brent 1d (BZ=F) | Dış | 7 | 85.7% | 1.55 | 4.77% | -11.58% | 18.61% | yetersiz örnek |
| S044 | SPX500 1d (^GSPC) | İç | 13 | 53.8% | 1.10 | 0.87% | -10.47% | 46.92% | yetersiz örnek |
| S044 | SPX500 1d (^GSPC) | Dış | 17 | 52.9% | 1.41 | 3.98% | -5.86% | 53.69% | yetersiz örnek |
| S045 | BTC 1d | İç | 13 | 46.2% | 0.58 | -26.02% | -34.82% | 486.84% | yetersiz örnek |
| S045 | BTC 1d | Dış | 13 | 46.2% | 1.02 | -3.75% | -21.78% | 2.95% | yetersiz örnek |
| S045 | BTC 4h | İç | 77 | 50.6% | 1.59 | 78.51% | -28.99% | 486.84% |  |
| S045 | BTC 4h | Dış | 93 | 47.3% | 1.06 | 2.52% | -26.26% | 3.15% |  |
| S045 | ETH 1d | İç | 14 | 64.3% | 1.27 | 7.20% | -43.82% | 1664.23% | yetersiz örnek |
| S045 | ETH 1d | Dış | 10 | 60.0% | 2.14 | 37.92% | -25.51% | -41.33% | yetersiz örnek |
| S045 | ETH 4h | İç | 80 | 50.0% | 1.05 | -5.83% | -50.85% | 1664.23% |  |
| S045 | ETH 4h | Dış | 69 | 50.7% | 1.52 | 56.52% | -33.15% | -41.38% |  |
| S045 | XAUUSD 1d (GC=F) | İç | 17 | 58.8% | 1.77 | 12.50% | -15.76% | 36.39% | yetersiz örnek |
| S045 | XAUUSD 1d (GC=F) | Dış | 10 | 50.0% | 1.25 | 2.30% | -12.32% | 82.42% | yetersiz örnek |
| S045 | Brent 1d (BZ=F) | İç | 15 | 60.0% | 0.79 | -12.92% | -30.14% | 15.83% | yetersiz örnek |
| S045 | Brent 1d (BZ=F) | Dış | 13 | 38.5% | 0.51 | -17.39% | -30.40% | 18.61% | yetersiz örnek |
| S045 | SPX500 1d (^GSPC) | İç | 17 | 29.4% | 0.37 | -26.44% | -29.39% | 46.92% | yetersiz örnek |
| S045 | SPX500 1d (^GSPC) | Dış | 19 | 47.4% | 0.95 | -2.03% | -17.21% | 53.69% | yetersiz örnek |
| S046 | BTC 1d | İç | 51 | 35.3% | 3.18 | 1319.52% | -55.09% | 486.84% |  |
| S046 | BTC 1d | Dış | 45 | 31.1% | 2.57 | 308.52% | -38.55% | 2.95% |  |
| S046 | BTC 4h | İç | 360 | 25.0% | 1.42 | 369.78% | -66.89% | 486.84% |  |
| S046 | BTC 4h | Dış | 278 | 27.7% | 1.17 | 35.16% | -52.53% | 3.15% |  |
| S046 | ETH 1d | İç | 49 | 36.7% | 3.07 | 1720.78% | -69.01% | 1664.23% |  |
| S046 | ETH 1d | Dış | 39 | 33.3% | 2.37 | 466.76% | -69.41% | -41.33% |  |
| S046 | ETH 4h | İç | 369 | 26.0% | 1.13 | -12.66% | -68.58% | 1664.23% |  |
| S046 | ETH 4h | Dış | 318 | 23.3% | 0.92 | -71.36% | -90.40% | -41.38% |  |
| S046 | XAUUSD 1d (GC=F) | İç | 44 | 29.5% | 1.04 | -0.55% | -26.54% | 36.39% |  |
| S046 | XAUUSD 1d (GC=F) | Dış | 25 | 36.0% | 2.65 | 75.26% | -16.99% | 82.42% | yetersiz örnek |
| S046 | Brent 1d (BZ=F) | İç | 42 | 26.2% | 1.74 | 72.07% | -71.98% | 15.83% |  |
| S046 | Brent 1d (BZ=F) | Dış | 34 | 29.4% | 0.95 | -15.85% | -42.91% | 18.61% |  |
| S046 | SPX500 1d (^GSPC) | İç | 32 | 43.8% | 2.16 | 51.90% | -22.23% | 46.92% |  |
| S046 | SPX500 1d (^GSPC) | Dış | 27 | 29.6% | 1.47 | 13.81% | -17.02% | 53.69% | yetersiz örnek |
| S047 | BTC 1d | İç | 21 | 52.4% | 7.66 | 1454.08% | -39.54% | 486.84% | yetersiz örnek |
| S047 | BTC 1d | Dış | 19 | 26.3% | 0.49 | -38.26% | -47.85% | 2.95% | yetersiz örnek |
| S047 | BTC 4h | İç | 171 | 20.5% | 1.39 | 114.36% | -59.97% | 486.84% |  |
| S047 | BTC 4h | Dış | 116 | 30.2% | 1.78 | 182.13% | -42.76% | 3.15% |  |
| S047 | ETH 1d | İç | 25 | 40.0% | 5.30 | 912.15% | -71.63% | 1664.23% | yetersiz örnek |
| S047 | ETH 1d | Dış | 17 | 41.2% | 2.13 | 95.14% | -48.98% | -41.33% | yetersiz örnek |
| S047 | ETH 4h | İç | 158 | 29.7% | 1.84 | 805.76% | -46.61% | 1664.23% |  |
| S047 | ETH 4h | Dış | 125 | 24.8% | 1.71 | 310.80% | -52.53% | -41.38% |  |
| S047 | XAUUSD 1d (GC=F) | İç | 24 | 20.8% | 0.40 | -25.62% | -30.43% | 36.39% | yetersiz örnek |
| S047 | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 5.21 | 58.01% | -26.84% | 82.42% | yetersiz örnek |
| S047 | Brent 1d (BZ=F) | İç | 17 | 47.1% | 3.73 | 156.81% | -58.34% | 15.83% | yetersiz örnek |
| S047 | Brent 1d (BZ=F) | Dış | 14 | 50.0% | 2.23 | 33.20% | -35.63% | 18.61% | yetersiz örnek |
| S047 | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 0.35 | -27.72% | -34.51% | 46.92% | yetersiz örnek |
| S047 | SPX500 1d (^GSPC) | Dış | 7 | 42.9% | 2.14 | 11.50% | -16.13% | 53.69% | yetersiz örnek |
| S048 | BTC 1d | İç | 81 | 30.9% | 1.90 | 339.84% | -58.87% | 486.84% |  |
| S048 | BTC 1d | Dış | 64 | 26.6% | 1.60 | 82.15% | -47.39% | 2.95% |  |
| S048 | BTC 4h | İç | 527 | 25.2% | 1.17 | 66.50% | -67.40% | 486.84% |  |
| S048 | BTC 4h | Dış | 383 | 26.9% | 1.08 | 3.22% | -59.61% | 3.15% |  |
| S048 | ETH 1d | İç | 74 | 31.1% | 2.80 | 1790.14% | -58.96% | 1664.23% |  |
| S048 | ETH 1d | Dış | 56 | 28.6% | 1.88 | 262.97% | -71.89% | -41.33% |  |
| S048 | ETH 4h | İç | 499 | 30.5% | 1.49 | 1908.83% | -74.84% | 1664.23% |  |
| S048 | ETH 4h | Dış | 396 | 28.5% | 1.19 | 65.68% | -70.91% | -41.38% |  |
| S048 | XAUUSD 1d (GC=F) | İç | 59 | 27.1% | 0.70 | -21.02% | -27.96% | 36.39% |  |
| S048 | XAUUSD 1d (GC=F) | Dış | 38 | 31.6% | 1.92 | 58.68% | -23.31% | 82.42% |  |
| S048 | Brent 1d (BZ=F) | İç | 59 | 27.1% | 1.59 | 68.89% | -71.11% | 15.83% |  |
| S048 | Brent 1d (BZ=F) | Dış | 61 | 24.6% | 0.72 | -52.19% | -65.44% | 18.61% |  |
| S048 | SPX500 1d (^GSPC) | İç | 45 | 40.0% | 1.29 | 16.07% | -28.54% | 46.92% |  |
| S048 | SPX500 1d (^GSPC) | Dış | 35 | 20.0% | 1.01 | -2.21% | -23.59% | 53.69% |  |
| S049 | BTC 1d | İç | 52 | 28.8% | 2.52 | 355.33% | -51.94% | 486.84% |  |
| S049 | BTC 1d | Dış | 41 | 31.7% | 1.58 | 48.27% | -39.67% | 2.95% |  |
| S049 | BTC 4h | İç | 338 | 27.5% | 1.50 | 482.54% | -46.04% | 486.84% |  |
| S049 | BTC 4h | Dış | 240 | 28.7% | 1.24 | 58.49% | -42.76% | 3.15% |  |
| S049 | ETH 1d | İç | 41 | 36.6% | 4.01 | 1726.34% | -57.15% | 1664.23% |  |
| S049 | ETH 1d | Dış | 35 | 34.3% | 2.72 | 498.75% | -56.69% | -41.33% |  |
| S049 | ETH 4h | İç | 335 | 29.6% | 1.43 | 477.01% | -46.76% | 1664.23% |  |
| S049 | ETH 4h | Dış | 274 | 26.6% | 1.19 | 40.17% | -60.30% | -41.38% |  |
| S049 | XAUUSD 1d (GC=F) | İç | 46 | 30.4% | 0.71 | -16.25% | -29.61% | 36.39% |  |
| S049 | XAUUSD 1d (GC=F) | Dış | 19 | 31.6% | 3.09 | 61.74% | -15.04% | 82.42% | yetersiz örnek |
| S049 | Brent 1d (BZ=F) | İç | 37 | 32.4% | 1.57 | 46.33% | -56.53% | 15.83% |  |
| S049 | Brent 1d (BZ=F) | Dış | 35 | 25.7% | 0.81 | -28.76% | -51.34% | 18.61% |  |
| S049 | SPX500 1d (^GSPC) | İç | 30 | 43.3% | 2.60 | 55.07% | -19.83% | 46.92% |  |
| S049 | SPX500 1d (^GSPC) | Dış | 28 | 25.0% | 0.72 | -9.79% | -18.86% | 53.69% | yetersiz örnek |
| S050 | BTC 1d | İç | 75 | 37.3% | 2.18 | 341.16% | -35.17% | 486.84% |  |
| S050 | BTC 1d | Dış | 56 | 28.6% | 0.90 | -19.04% | -38.31% | 2.95% |  |
| S050 | BTC 4h | İç | 448 | 29.0% | 0.89 | -54.99% | -67.49% | 486.84% |  |
| S050 | BTC 4h | Dış | 322 | 30.4% | 0.94 | -26.33% | -58.47% | 3.15% |  |
| S050 | ETH 1d | İç | 61 | 26.2% | 0.85 | -45.07% | -65.68% | 1664.23% |  |
| S050 | ETH 1d | Dış | 46 | 30.4% | 1.71 | 79.31% | -40.72% | -41.33% |  |
| S050 | ETH 4h | İç | 445 | 33.9% | 1.37 | 283.39% | -55.59% | 1664.23% |  |
| S050 | ETH 4h | Dış | 347 | 27.7% | 0.72 | -74.68% | -79.03% | -41.38% |  |
| S050 | XAUUSD 1d (GC=F) | İç | 54 | 27.8% | 0.80 | -9.97% | -26.08% | 36.39% |  |
| S050 | XAUUSD 1d (GC=F) | Dış | 32 | 25.0% | 0.82 | -7.41% | -22.34% | 82.42% |  |
| S050 | Brent 1d (BZ=F) | İç | 52 | 28.8% | 1.10 | 1.90% | -38.71% | 15.83% |  |
| S050 | Brent 1d (BZ=F) | Dış | 48 | 20.8% | 0.57 | -37.33% | -47.55% | 18.61% |  |
| S050 | SPX500 1d (^GSPC) | İç | 44 | 40.9% | 0.68 | -14.00% | -23.86% | 46.92% |  |
| S050 | SPX500 1d (^GSPC) | Dış | 34 | 35.3% | 0.96 | -2.07% | -10.41% | 53.69% |  |
| S051 | BTC 1d | İç | 118 | 28.8% | 1.66 | 318.04% | -52.18% | 486.84% |  |
| S051 | BTC 1d | Dış | 72 | 41.7% | 2.02 | 197.92% | -37.76% | 2.95% |  |
| S051 | BTC 4h | İç | 669 | 28.1% | 1.21 | 162.16% | -55.90% | 486.84% |  |
| S051 | BTC 4h | Dış | 468 | 27.1% | 1.00 | -24.07% | -59.17% | 3.15% |  |
| S051 | ETH 1d | İç | 100 | 33.0% | 2.35 | 1588.23% | -57.12% | 1664.23% |  |
| S051 | ETH 1d | Dış | 86 | 33.7% | 1.70 | 263.54% | -42.66% | -41.33% |  |
| S051 | ETH 4h | İç | 663 | 31.2% | 1.39 | 1068.54% | -62.54% | 1664.23% |  |
| S051 | ETH 4h | Dış | 514 | 28.0% | 1.13 | 38.63% | -54.24% | -41.38% |  |
| S051 | XAUUSD 1d (GC=F) | İç | 78 | 29.5% | 0.72 | -27.28% | -38.28% | 36.39% |  |
| S051 | XAUUSD 1d (GC=F) | Dış | 59 | 30.5% | 1.20 | 11.43% | -30.00% | 82.42% |  |
| S051 | Brent 1d (BZ=F) | İç | 69 | 33.3% | 1.53 | 62.20% | -61.63% | 15.83% |  |
| S051 | Brent 1d (BZ=F) | Dış | 68 | 26.5% | 0.82 | -34.31% | -56.14% | 18.61% |  |
| S051 | SPX500 1d (^GSPC) | İç | 80 | 36.2% | 1.08 | 1.83% | -37.44% | 46.92% |  |
| S051 | SPX500 1d (^GSPC) | Dış | 56 | 35.7% | 0.80 | -12.32% | -32.97% | 53.69% |  |
| S052 | BTC 1d | İç | 28 | 21.4% | 2.03 | 97.46% | -55.59% | 486.84% | yetersiz örnek |
| S052 | BTC 1d | Dış | 17 | 58.8% | 8.07 | 544.60% | -33.23% | 2.95% | yetersiz örnek |
| S052 | BTC 4h | İç | 186 | 25.8% | 1.68 | 399.34% | -47.12% | 486.84% |  |
| S052 | BTC 4h | Dış | 146 | 25.3% | 1.65 | 169.98% | -42.46% | 3.15% |  |
| S052 | ETH 1d | İç | 25 | 36.0% | 6.09 | 960.86% | -66.14% | 1664.23% | yetersiz örnek |
| S052 | ETH 1d | Dış | 25 | 32.0% | 3.04 | 352.26% | -47.81% | -41.33% | yetersiz örnek |
| S052 | ETH 4h | İç | 220 | 22.7% | 1.00 | -59.26% | -84.27% | 1664.23% |  |
| S052 | ETH 4h | Dış | 151 | 26.5% | 1.52 | 169.29% | -52.94% | -41.38% |  |
| S052 | XAUUSD 1d (GC=F) | İç | 28 | 25.0% | 0.72 | -11.40% | -31.73% | 36.39% | yetersiz örnek |
| S052 | XAUUSD 1d (GC=F) | Dış | 12 | 41.7% | 5.89 | 121.98% | -21.38% | 82.42% | yetersiz örnek |
| S052 | Brent 1d (BZ=F) | İç | 21 | 33.3% | 1.66 | 31.55% | -62.54% | 15.83% | yetersiz örnek |
| S052 | Brent 1d (BZ=F) | Dış | 17 | 17.6% | 0.19 | -40.22% | -45.71% | 18.61% | yetersiz örnek |
| S052 | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 1.71 | 16.36% | -27.95% | 46.92% | yetersiz örnek |
| S052 | SPX500 1d (^GSPC) | Dış | 19 | 26.3% | 1.12 | 1.35% | -19.56% | 53.69% | yetersiz örnek |
| S054 | BTC 1d | İç | 49 | 30.6% | 2.74 | 677.81% | -55.54% | 486.84% |  |
| S054 | BTC 1d | Dış | 40 | 32.5% | 1.79 | 101.03% | -47.85% | 2.95% |  |
| S054 | BTC 4h | İç | 359 | 21.7% | 0.87 | -77.69% | -87.84% | 486.84% |  |
| S054 | BTC 4h | Dış | 241 | 26.1% | 1.39 | 146.35% | -47.63% | 3.15% |  |
| S054 | ETH 1d | İç | 49 | 32.7% | 2.84 | 513.93% | -72.80% | 1664.23% |  |
| S054 | ETH 1d | Dış | 36 | 27.8% | 1.58 | 59.52% | -58.54% | -41.33% |  |
| S054 | ETH 4h | İç | 346 | 27.7% | 0.99 | -67.82% | -93.68% | 1664.23% |  |
| S054 | ETH 4h | Dış | 261 | 28.4% | 1.29 | 119.58% | -63.63% | -41.38% |  |
| S054 | XAUUSD 1d (GC=F) | İç | 45 | 22.2% | 0.74 | -18.17% | -30.05% | 36.39% |  |
| S054 | XAUUSD 1d (GC=F) | Dış | 22 | 31.8% | 2.57 | 62.46% | -25.64% | 82.42% | yetersiz örnek |
| S054 | Brent 1d (BZ=F) | İç | 34 | 35.3% | 2.14 | 115.66% | -51.91% | 15.83% |  |
| S054 | Brent 1d (BZ=F) | Dış | 43 | 27.9% | 0.71 | -46.62% | -63.33% | 18.61% |  |
| S054 | SPX500 1d (^GSPC) | İç | 36 | 30.6% | 0.76 | -19.48% | -27.04% | 46.92% |  |
| S054 | SPX500 1d (^GSPC) | Dış | 20 | 30.0% | 1.19 | 3.22% | -19.75% | 53.69% | yetersiz örnek |
| S055 | BTC 1d | İç | 47 | 34.0% | 3.37 | 1168.91% | -51.06% | 486.84% |  |
| S055 | BTC 1d | Dış | 35 | 34.3% | 2.08 | 156.24% | -46.68% | 2.95% |  |
| S055 | BTC 4h | İç | 342 | 22.5% | 0.89 | -74.46% | -85.69% | 486.84% |  |
| S055 | BTC 4h | Dış | 248 | 24.6% | 1.35 | 116.71% | -51.16% | 3.15% |  |
| S055 | ETH 1d | İç | 50 | 32.0% | 2.47 | 278.47% | -76.30% | 1664.23% |  |
| S055 | ETH 1d | Dış | 33 | 27.3% | 1.77 | 94.45% | -52.79% | -41.33% |  |
| S055 | ETH 4h | İç | 348 | 25.9% | 1.01 | -65.16% | -91.50% | 1664.23% |  |
| S055 | ETH 4h | Dış | 249 | 28.9% | 1.27 | 94.46% | -59.72% | -41.38% |  |
| S055 | XAUUSD 1d (GC=F) | İç | 43 | 20.9% | 0.72 | -19.41% | -31.11% | 36.39% |  |
| S055 | XAUUSD 1d (GC=F) | Dış | 23 | 39.1% | 2.97 | 63.40% | -20.13% | 82.42% | yetersiz örnek |
| S055 | Brent 1d (BZ=F) | İç | 34 | 32.4% | 1.60 | 45.69% | -58.64% | 15.83% |  |
| S055 | Brent 1d (BZ=F) | Dış | 41 | 26.8% | 0.78 | -38.60% | -56.78% | 18.61% |  |
| S055 | SPX500 1d (^GSPC) | İç | 34 | 32.4% | 0.97 | -4.75% | -22.67% | 46.92% |  |
| S055 | SPX500 1d (^GSPC) | Dış | 20 | 30.0% | 1.19 | 3.22% | -19.75% | 53.69% | yetersiz örnek |
| S056 | BTC 1d | İç | 14 | 42.9% | 4.47 | 385.52% | -49.93% | 486.84% | yetersiz örnek |
| S056 | BTC 1d | Dış | 17 | 29.4% | 3.04 | 176.95% | -37.80% | 2.95% | yetersiz örnek |
| S056 | BTC 4h | İç | 138 | 20.3% | 1.72 | 172.32% | -65.40% | 486.84% |  |
| S056 | BTC 4h | Dış | 101 | 29.7% | 2.15 | 314.30% | -37.91% | 3.15% |  |
| S056 | ETH 1d | İç | 20 | 35.0% | 5.87 | 686.06% | -69.23% | 1664.23% | yetersiz örnek |
| S056 | ETH 1d | Dış | 16 | 37.5% | 2.93 | 234.55% | -59.47% | -41.33% | yetersiz örnek |
| S056 | ETH 4h | İç | 147 | 18.4% | 1.44 | 41.51% | -74.10% | 1664.23% |  |
| S056 | ETH 4h | Dış | 108 | 20.4% | 1.57 | 138.23% | -59.84% | -41.38% |  |
| S056 | XAUUSD 1d (GC=F) | İç | 18 | 44.4% | 2.40 | 29.67% | -16.41% | 36.39% | yetersiz örnek |
| S056 | XAUUSD 1d (GC=F) | Dış | 7 | 57.1% | 10.03 | 114.65% | -17.71% | 82.42% | yetersiz örnek |
| S056 | Brent 1d (BZ=F) | İç | 11 | 54.5% | 5.64 | 152.26% | -54.30% | 15.83% | yetersiz örnek |
| S056 | Brent 1d (BZ=F) | Dış | 18 | 27.8% | 0.31 | -37.36% | -47.82% | 18.61% | yetersiz örnek |
| S056 | SPX500 1d (^GSPC) | İç | 20 | 15.0% | 1.15 | -4.35% | -35.81% | 46.92% | yetersiz örnek |
| S056 | SPX500 1d (^GSPC) | Dış | 5 | 60.0% | 7.65 | 42.61% | -15.22% | 53.69% | yetersiz örnek |
| S057 | BTC 1d | İç | 93 | 22.6% | 3.09 | 881.80% | -53.27% | 486.84% |  |
| S057 | BTC 1d | Dış | 71 | 22.5% | 2.18 | 210.73% | -44.28% | 2.95% |  |
| S057 | BTC 4h | İç | 594 | 19.0% | 1.40 | 397.10% | -63.14% | 486.84% |  |
| S057 | BTC 4h | Dış | 500 | 20.8% | 1.06 | -6.53% | -64.83% | 3.15% |  |
| S057 | ETH 1d | İç | 93 | 25.8% | 2.63 | 902.75% | -67.83% | 1664.23% |  |
| S057 | ETH 1d | Dış | 81 | 18.5% | 1.73 | 157.27% | -65.23% | -41.33% |  |
| S057 | ETH 4h | İç | 684 | 19.3% | 1.37 | 456.20% | -62.46% | 1664.23% |  |
| S057 | ETH 4h | Dış | 536 | 17.2% | 1.11 | 2.12% | -71.73% | -41.38% |  |
| S057 | XAUUSD 1d (GC=F) | İç | 86 | 20.9% | 0.59 | -31.39% | -39.77% | 36.39% |  |
| S057 | XAUUSD 1d (GC=F) | Dış | 43 | 20.9% | 2.73 | 85.71% | -19.57% | 82.42% |  |
| S057 | Brent 1d (BZ=F) | İç | 81 | 22.2% | 1.43 | 36.54% | -63.65% | 15.83% |  |
| S057 | Brent 1d (BZ=F) | Dış | 62 | 22.6% | 1.22 | 6.64% | -47.09% | 18.61% |  |
| S057 | SPX500 1d (^GSPC) | İç | 70 | 34.3% | 1.38 | 24.63% | -27.92% | 46.92% |  |
| S057 | SPX500 1d (^GSPC) | Dış | 53 | 32.1% | 1.29 | 9.63% | -14.80% | 53.69% |  |
| S059 | BTC 1d | İç | 33 | 33.3% | 0.61 | -55.60% | -67.22% | 486.84% |  |
| S059 | BTC 1d | Dış | 16 | 37.5% | 0.51 | -29.86% | -29.86% | 2.95% | yetersiz örnek |
| S059 | BTC 4h | İç | 136 | 47.1% | 0.71 | -59.36% | -67.50% | 486.84% |  |
| S059 | BTC 4h | Dış | 104 | 46.2% | 0.89 | -22.81% | -32.65% | 3.15% |  |
| S059 | ETH 1d | İç | 26 | 46.2% | 0.81 | -34.59% | -55.25% | 1664.23% | yetersiz örnek |
| S059 | ETH 1d | Dış | 20 | 40.0% | 0.53 | -41.39% | -41.64% | -41.33% | yetersiz örnek |
| S059 | ETH 4h | İç | 144 | 43.8% | 0.42 | -93.71% | -95.53% | 1664.23% |  |
| S059 | ETH 4h | Dış | 122 | 51.6% | 0.94 | -23.06% | -40.75% | -41.38% |  |
| S059 | XAUUSD 1d (GC=F) | İç | 14 | 71.4% | 3.87 | 34.76% | -6.42% | 36.39% | yetersiz örnek |
| S059 | XAUUSD 1d (GC=F) | Dış | 15 | 40.0% | 0.88 | -4.35% | -19.53% | 82.42% | yetersiz örnek |
| S059 | Brent 1d (BZ=F) | İç | 16 | 56.2% | 1.36 | 12.65% | -35.29% | 15.83% | yetersiz örnek |
| S059 | Brent 1d (BZ=F) | Dış | 10 | 80.0% | 2.15 | 22.26% | -17.32% | 18.61% | yetersiz örnek |
| S059 | SPX500 1d (^GSPC) | İç | 12 | 50.0% | 0.70 | -8.61% | -18.51% | 46.92% | yetersiz örnek |
| S059 | SPX500 1d (^GSPC) | Dış | 7 | 71.4% | 2.18 | 5.34% | -5.23% | 53.69% | yetersiz örnek |
| S060 | BTC 1d | İç | 164 | 23.2% | 1.58 | 294.51% | -54.53% | 486.84% |  |
| S060 | BTC 1d | Dış | 126 | 24.6% | 1.56 | 105.47% | -48.82% | 2.95% |  |
| S060 | BTC 4h | İç | 1041 | 21.3% | 1.16 | 95.19% | -79.31% | 486.84% |  |
| S060 | BTC 4h | Dış | 792 | 20.8% | 0.94 | -55.59% | -78.86% | 3.15% |  |
| S060 | ETH 1d | İç | 175 | 24.0% | 1.84 | 873.62% | -60.83% | 1664.23% |  |
| S060 | ETH 1d | Dış | 107 | 33.6% | 2.24 | 744.84% | -38.22% | -41.33% |  |
| S060 | ETH 4h | İç | 1012 | 23.9% | 1.46 | 2887.53% | -54.71% | 1664.23% |  |
| S060 | ETH 4h | Dış | 846 | 22.6% | 0.99 | -53.01% | -80.81% | -41.38% |  |
| S060 | XAUUSD 1d (GC=F) | İç | 138 | 19.6% | 0.66 | -36.47% | -48.25% | 36.39% |  |
| S060 | XAUUSD 1d (GC=F) | Dış | 104 | 25.0% | 1.18 | 12.56% | -27.66% | 82.42% |  |
| S060 | Brent 1d (BZ=F) | İç | 117 | 29.9% | 1.79 | 176.45% | -49.73% | 15.83% |  |
| S060 | Brent 1d (BZ=F) | Dış | 122 | 18.0% | 0.70 | -58.36% | -65.69% | 18.61% |  |
| S060 | SPX500 1d (^GSPC) | İç | 126 | 23.0% | 0.94 | -12.22% | -43.75% | 46.92% |  |
| S060 | SPX500 1d (^GSPC) | Dış | 98 | 32.7% | 0.94 | -7.21% | -22.49% | 53.69% |  |
| S061 | BTC 1d | İç | 21 | 52.4% | 7.66 | 1454.08% | -39.54% | 486.84% | yetersiz örnek |
| S061 | BTC 1d | Dış | 19 | 26.3% | 0.49 | -38.26% | -47.85% | 2.95% | yetersiz örnek |
| S061 | BTC 4h | İç | 171 | 20.5% | 1.39 | 114.36% | -59.97% | 486.84% |  |
| S061 | BTC 4h | Dış | 116 | 30.2% | 1.78 | 182.13% | -42.76% | 3.15% |  |
| S061 | ETH 1d | İç | 25 | 40.0% | 5.30 | 912.15% | -71.63% | 1664.23% | yetersiz örnek |
| S061 | ETH 1d | Dış | 17 | 41.2% | 2.13 | 95.14% | -48.98% | -41.33% | yetersiz örnek |
| S061 | ETH 4h | İç | 158 | 29.7% | 1.84 | 805.76% | -46.61% | 1664.23% |  |
| S061 | ETH 4h | Dış | 125 | 24.8% | 1.71 | 310.80% | -52.53% | -41.38% |  |
| S061 | XAUUSD 1d (GC=F) | İç | 24 | 20.8% | 0.40 | -25.62% | -30.43% | 36.39% | yetersiz örnek |
| S061 | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 5.21 | 58.01% | -26.84% | 82.42% | yetersiz örnek |
| S061 | Brent 1d (BZ=F) | İç | 17 | 47.1% | 3.73 | 156.81% | -58.34% | 15.83% | yetersiz örnek |
| S061 | Brent 1d (BZ=F) | Dış | 14 | 50.0% | 2.23 | 33.20% | -35.63% | 18.61% | yetersiz örnek |
| S061 | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 0.35 | -27.72% | -34.51% | 46.92% | yetersiz örnek |
| S061 | SPX500 1d (^GSPC) | Dış | 7 | 42.9% | 2.14 | 11.50% | -16.13% | 53.69% | yetersiz örnek |
| S062 | BTC 1d | İç | 9 | 22.2% | 4.01 | 138.14% | -69.45% | 486.84% | yetersiz örnek |
| S062 | BTC 1d | Dış | 3 | 66.7% | 10.91 | 62.11% | -28.56% | 2.95% | yetersiz örnek |
| S062 | BTC 4h | İç | 37 | 27.0% | 5.31 | 647.59% | -57.22% | 486.84% |  |
| S062 | BTC 4h | Dış | 35 | 22.9% | 2.08 | 80.47% | -40.16% | 3.15% |  |
| S062 | ETH 1d | İç | 7 | 14.3% | 0.26 | -50.39% | -67.82% | 1664.23% | yetersiz örnek |
| S062 | ETH 1d | Dış | 7 | 14.3% | 0.59 | -28.84% | -63.46% | -41.33% | yetersiz örnek |
| S062 | ETH 4h | İç | 47 | 19.1% | 1.19 | 0.40% | -73.10% | 1664.23% |  |
| S062 | ETH 4h | Dış | 33 | 18.2% | 2.18 | 119.13% | -63.50% | -41.38% |  |
| S062 | XAUUSD 1d (GC=F) | İç | 10 | 20.0% | 0.35 | -13.77% | -21.31% | 36.39% | yetersiz örnek |
| S062 | XAUUSD 1d (GC=F) | Dış | 3 | 33.3% | 0.95 | -1.19% | -11.59% | 82.42% | yetersiz örnek |
| S062 | Brent 1d (BZ=F) | İç | 5 | 40.0% | 4.68 | 60.17% | -39.35% | 15.83% | yetersiz örnek |
| S062 | Brent 1d (BZ=F) | Dış | 5 | 40.0% | 3.52 | 29.73% | -39.53% | 18.61% | yetersiz örnek |
| S062 | SPX500 1d (^GSPC) | İç | 6 | 33.3% | 0.90 | -4.16% | -24.98% | 46.92% | yetersiz örnek |
| S062 | SPX500 1d (^GSPC) | Dış | 2 | 50.0% | 3.36 | 14.39% | -13.73% | 53.69% | yetersiz örnek |
| S064 | BTC 1d | İç | 71 | 29.6% | 2.64 | 1034.35% | -43.01% | 486.84% |  |
| S064 | BTC 1d | Dış | 53 | 26.4% | 2.45 | 290.55% | -35.67% | 2.95% |  |
| S064 | BTC 4h | İç | 428 | 27.1% | 1.35 | 296.57% | -64.51% | 486.84% |  |
| S064 | BTC 4h | Dış | 330 | 24.8% | 1.12 | 11.61% | -63.05% | 3.15% |  |
| S064 | ETH 1d | İç | 61 | 31.1% | 2.67 | 1033.99% | -68.93% | 1664.23% |  |
| S064 | ETH 1d | Dış | 41 | 31.7% | 2.37 | 502.73% | -70.08% | -41.33% |  |
| S064 | ETH 4h | İç | 440 | 25.5% | 1.14 | -6.08% | -75.39% | 1664.23% |  |
| S064 | ETH 4h | Dış | 350 | 22.6% | 0.96 | -60.84% | -86.96% | -41.38% |  |
| S064 | XAUUSD 1d (GC=F) | İç | 52 | 28.8% | 0.71 | -19.77% | -34.42% | 36.39% |  |
| S064 | XAUUSD 1d (GC=F) | Dış | 33 | 30.3% | 2.17 | 65.83% | -21.93% | 82.42% |  |
| S064 | Brent 1d (BZ=F) | İç | 48 | 25.0% | 1.65 | 61.23% | -69.63% | 15.83% |  |
| S064 | Brent 1d (BZ=F) | Dış | 44 | 25.0% | 1.00 | -15.05% | -46.19% | 18.61% |  |
| S064 | SPX500 1d (^GSPC) | İç | 42 | 40.5% | 1.85 | 48.34% | -20.96% | 46.92% |  |
| S064 | SPX500 1d (^GSPC) | Dış | 35 | 20.0% | 1.05 | -0.97% | -21.24% | 53.69% |  |
| S065 | BTC 1d | İç | 66 | 42.4% | 1.11 | -27.80% | -68.21% | 486.84% |  |
| S065 | BTC 1d | Dış | 48 | 39.6% | 0.56 | -51.57% | -52.98% | 2.95% |  |
| S065 | BTC 4h | İç | 338 | 38.5% | 0.69 | -85.07% | -91.04% | 486.84% |  |
| S065 | BTC 4h | Dış | 268 | 38.1% | 0.72 | -67.36% | -72.53% | 3.15% |  |
| S065 | ETH 1d | İç | 63 | 36.5% | 0.61 | -81.46% | -87.26% | 1664.23% |  |
| S065 | ETH 1d | Dış | 41 | 36.6% | 0.55 | -66.07% | -68.14% | -41.33% |  |
| S065 | ETH 4h | İç | 351 | 39.6% | 0.80 | -88.05% | -93.60% | 1664.23% |  |
| S065 | ETH 4h | Dış | 275 | 42.9% | 0.84 | -66.51% | -70.74% | -41.38% |  |
| S065 | XAUUSD 1d (GC=F) | İç | 34 | 38.2% | 1.21 | 7.01% | -23.52% | 36.39% |  |
| S065 | XAUUSD 1d (GC=F) | Dış | 36 | 33.3% | 0.39 | -38.26% | -44.61% | 82.42% |  |
| S065 | Brent 1d (BZ=F) | İç | 38 | 44.7% | 1.09 | -3.76% | -50.40% | 15.83% |  |
| S065 | Brent 1d (BZ=F) | Dış | 22 | 50.0% | 0.98 | -11.04% | -53.22% | 18.61% | yetersiz örnek |
| S065 | SPX500 1d (^GSPC) | İç | 36 | 30.6% | 0.98 | -7.76% | -35.45% | 46.92% |  |
| S065 | SPX500 1d (^GSPC) | Dış | 32 | 25.0% | 1.01 | -1.44% | -17.39% | 53.69% |  |
| S066 | BTC 1d | İç | 123 | 30.9% | 1.28 | 34.56% | -74.07% | 486.84% |  |
| S066 | BTC 1d | Dış | 82 | 32.9% | 1.66 | 136.28% | -54.26% | 2.95% |  |
| S066 | BTC 4h | İç | 876 | 25.8% | 0.89 | -90.20% | -94.93% | 486.84% |  |
| S066 | BTC 4h | Dış | 590 | 28.8% | 0.91 | -61.27% | -75.01% | 3.15% |  |
| S066 | ETH 1d | İç | 125 | 32.0% | 1.96 | 958.37% | -62.41% | 1664.23% |  |
| S066 | ETH 1d | Dış | 98 | 35.7% | 1.41 | 101.84% | -67.79% | -41.33% |  |
| S066 | ETH 4h | İç | 824 | 30.1% | 1.13 | 26.09% | -88.55% | 1664.23% |  |
| S066 | ETH 4h | Dış | 578 | 32.2% | 1.07 | 1.08% | -69.33% | -41.38% |  |
| S066 | XAUUSD 1d (GC=F) | İç | 92 | 33.7% | 0.80 | -21.24% | -32.11% | 36.39% |  |
| S066 | XAUUSD 1d (GC=F) | Dış | 66 | 28.8% | 0.78 | -26.14% | -44.58% | 82.42% |  |
| S066 | Brent 1d (BZ=F) | İç | 90 | 30.0% | 1.15 | -1.88% | -64.90% | 15.83% |  |
| S066 | Brent 1d (BZ=F) | Dış | 73 | 28.8% | 0.92 | -25.51% | -66.35% | 18.61% |  |
| S066 | SPX500 1d (^GSPC) | İç | 67 | 43.3% | 1.26 | 19.44% | -23.04% | 46.92% |  |
| S066 | SPX500 1d (^GSPC) | Dış | 60 | 20.0% | 0.52 | -34.42% | -45.92% | 53.69% |  |
| S067 | BTC 1d | İç | 215 | 49.8% | 1.21 | 42.89% | -47.27% | 486.84% |  |
| S067 | BTC 1d | Dış | 153 | 51.6% | 1.01 | -3.88% | -34.24% | 2.95% |  |
| S067 | BTC 4h | İç | 1478 | 40.7% | 0.75 | -88.86% | -89.15% | 486.84% |  |
| S067 | BTC 4h | Dış | 1040 | 39.7% | 0.69 | -75.68% | -78.52% | 3.15% |  |
| S067 | ETH 1d | İç | 230 | 48.7% | 1.12 | 15.91% | -62.88% | 1664.23% |  |
| S067 | ETH 1d | Dış | 171 | 47.4% | 1.04 | -2.32% | -37.31% | -41.33% |  |
| S067 | ETH 4h | İç | 1418 | 41.0% | 0.80 | -89.19% | -90.33% | 1664.23% |  |
| S067 | ETH 4h | Dış | 1001 | 45.0% | 0.87 | -54.79% | -64.83% | -41.38% |  |
| S067 | XAUUSD 1d (GC=F) | İç | 147 | 49.0% | 0.80 | -12.15% | -12.98% | 36.39% |  |
| S067 | XAUUSD 1d (GC=F) | Dış | 98 | 42.9% | 0.73 | -13.33% | -18.14% | 82.42% |  |
| S067 | Brent 1d (BZ=F) | İç | 146 | 62.3% | 2.03 | 133.69% | -14.47% | 15.83% |  |
| S067 | Brent 1d (BZ=F) | Dış | 104 | 49.0% | 0.90 | -12.01% | -35.05% | 18.61% |  |
| S067 | SPX500 1d (^GSPC) | İç | 94 | 40.4% | 0.57 | -20.36% | -24.13% | 46.92% |  |
| S067 | SPX500 1d (^GSPC) | Dış | 69 | 58.0% | 1.04 | 0.90% | -11.25% | 53.69% |  |
| S068 | BTC 1d | İç | 13 | 30.8% | 1.28 | 0.21% | -46.67% | 486.84% | yetersiz örnek |
| S068 | BTC 1d | Dış | 1 | 0.0% | 0.00 | -6.69% | -10.40% | 2.95% | yetersiz örnek |
| S068 | BTC 4h | İç | 32 | 43.8% | 1.45 | 21.74% | -22.38% | 486.84% |  |
| S068 | BTC 4h | Dış | 42 | 42.9% | 1.10 | 2.53% | -18.95% | 3.15% |  |
| S068 | ETH 1d | İç | 3 | 33.3% | 0.11 | -10.72% | -20.25% | 1664.23% | yetersiz örnek |
| S068 | ETH 1d | Dış | 4 | 75.0% | 4.64 | 35.18% | -18.51% | -41.33% | yetersiz örnek |
| S068 | ETH 4h | İç | 37 | 43.2% | 1.05 | -2.96% | -30.97% | 1664.23% |  |
| S068 | ETH 4h | Dış | 29 | 37.9% | 1.93 | 34.97% | -28.24% | -41.38% | yetersiz örnek |
| S068 | XAUUSD 1d (GC=F) | İç | 5 | 80.0% | 8.97 | 15.97% | -4.35% | 36.39% | yetersiz örnek |
| S068 | XAUUSD 1d (GC=F) | Dış | 5 | 20.0% | 0.20 | -5.78% | -8.56% | 82.42% | yetersiz örnek |
| S068 | Brent 1d (BZ=F) | İç | 7 | 57.1% | 0.39 | -15.05% | -25.93% | 15.83% | yetersiz örnek |
| S068 | Brent 1d (BZ=F) | Dış | 0 | - | - | 0.00% | 0.00% | 18.61% | yetersiz örnek |
| S068 | SPX500 1d (^GSPC) | İç | 3 | 66.7% | 0.33 | -3.58% | -5.64% | 46.92% | yetersiz örnek |
| S068 | SPX500 1d (^GSPC) | Dış | 5 | 60.0% | 0.84 | -1.51% | -9.56% | 53.69% | yetersiz örnek |
| S069 | BTC 1d | İç | 9 | 22.2% | 4.01 | 138.14% | -69.45% | 486.84% | yetersiz örnek |
| S069 | BTC 1d | Dış | 3 | 66.7% | 10.91 | 62.11% | -28.56% | 2.95% | yetersiz örnek |
| S069 | BTC 4h | İç | 37 | 27.0% | 5.31 | 647.59% | -57.22% | 486.84% |  |
| S069 | BTC 4h | Dış | 35 | 22.9% | 2.08 | 80.47% | -40.16% | 3.15% |  |
| S069 | ETH 1d | İç | 7 | 14.3% | 0.26 | -50.39% | -67.82% | 1664.23% | yetersiz örnek |
| S069 | ETH 1d | Dış | 7 | 14.3% | 0.59 | -28.84% | -63.46% | -41.33% | yetersiz örnek |
| S069 | ETH 4h | İç | 47 | 19.1% | 1.19 | 0.40% | -73.10% | 1664.23% |  |
| S069 | ETH 4h | Dış | 33 | 18.2% | 2.18 | 119.13% | -63.50% | -41.38% |  |
| S069 | XAUUSD 1d (GC=F) | İç | 10 | 20.0% | 0.35 | -13.77% | -21.31% | 36.39% | yetersiz örnek |
| S069 | XAUUSD 1d (GC=F) | Dış | 3 | 33.3% | 0.95 | -1.19% | -11.59% | 82.42% | yetersiz örnek |
| S069 | Brent 1d (BZ=F) | İç | 5 | 40.0% | 4.68 | 60.17% | -39.35% | 15.83% | yetersiz örnek |
| S069 | Brent 1d (BZ=F) | Dış | 5 | 40.0% | 3.52 | 29.73% | -39.53% | 18.61% | yetersiz örnek |
| S069 | SPX500 1d (^GSPC) | İç | 6 | 33.3% | 0.90 | -4.16% | -24.98% | 46.92% | yetersiz örnek |
| S069 | SPX500 1d (^GSPC) | Dış | 2 | 50.0% | 3.36 | 14.39% | -13.73% | 53.69% | yetersiz örnek |
| S070 | BTC 1d | İç | 19 | 26.3% | 2.18 | 85.08% | -48.64% | 486.84% | yetersiz örnek |
| S070 | BTC 1d | Dış | 11 | 45.5% | 9.92 | 350.20% | -26.94% | 2.95% | yetersiz örnek |
| S070 | BTC 4h | İç | 113 | 30.1% | 1.85 | 278.10% | -40.51% | 486.84% |  |
| S070 | BTC 4h | Dış | 98 | 24.5% | 1.99 | 202.13% | -30.41% | 3.15% |  |
| S070 | ETH 1d | İç | 16 | 37.5% | 8.45 | 1038.90% | -55.86% | 1664.23% | yetersiz örnek |
| S070 | ETH 1d | Dış | 16 | 25.0% | 3.53 | 181.54% | -44.45% | -41.33% | yetersiz örnek |
| S070 | ETH 4h | İç | 135 | 23.0% | 1.25 | 13.68% | -65.98% | 1664.23% |  |
| S070 | ETH 4h | Dış | 97 | 29.9% | 1.69 | 168.97% | -44.14% | -41.38% |  |
| S070 | XAUUSD 1d (GC=F) | İç | 19 | 26.3% | 0.97 | -1.88% | -24.40% | 36.39% | yetersiz örnek |
| S070 | XAUUSD 1d (GC=F) | Dış | 7 | 57.1% | 12.03 | 128.76% | -20.13% | 82.42% | yetersiz örnek |
| S070 | Brent 1d (BZ=F) | İç | 13 | 38.5% | 1.81 | 19.41% | -32.39% | 15.83% | yetersiz örnek |
| S070 | Brent 1d (BZ=F) | Dış | 12 | 16.7% | 0.23 | -31.27% | -34.24% | 18.61% | yetersiz örnek |
| S070 | SPX500 1d (^GSPC) | İç | 10 | 20.0% | 2.66 | 28.01% | -17.04% | 46.92% | yetersiz örnek |
| S070 | SPX500 1d (^GSPC) | Dış | 12 | 16.7% | 0.46 | -9.37% | -15.28% | 53.69% | yetersiz örnek |
| S071 | BTC 1d | İç | 16 | 50.0% | 0.96 | -4.28% | -21.67% | 486.84% | yetersiz örnek |
| S071 | BTC 1d | Dış | 12 | 58.3% | 1.20 | 2.51% | -17.71% | 2.95% | yetersiz örnek |
| S071 | BTC 4h | İç | 108 | 52.8% | 0.71 | -41.94% | -49.48% | 486.84% |  |
| S071 | BTC 4h | Dış | 76 | 63.2% | 0.88 | -9.76% | -20.44% | 3.15% |  |
| S071 | ETH 1d | İç | 23 | 56.5% | 1.15 | 2.59% | -24.94% | 1664.23% | yetersiz örnek |
| S071 | ETH 1d | Dış | 8 | 62.5% | 1.59 | 6.87% | -22.93% | -41.33% | yetersiz örnek |
| S071 | ETH 4h | İç | 100 | 56.0% | 1.13 | 7.81% | -30.87% | 1664.23% |  |
| S071 | ETH 4h | Dış | 79 | 50.6% | 0.85 | -17.50% | -34.73% | -41.38% |  |
| S071 | XAUUSD 1d (GC=F) | İç | 22 | 59.1% | 1.97 | 15.81% | -7.44% | 36.39% | yetersiz örnek |
| S071 | XAUUSD 1d (GC=F) | Dış | 17 | 52.9% | 0.75 | -5.58% | -14.51% | 82.42% | yetersiz örnek |
| S071 | Brent 1d (BZ=F) | İç | 14 | 50.0% | 0.89 | -4.11% | -13.67% | 15.83% | yetersiz örnek |
| S071 | Brent 1d (BZ=F) | Dış | 7 | 85.7% | 1.55 | 4.77% | -11.58% | 18.61% | yetersiz örnek |
| S071 | SPX500 1d (^GSPC) | İç | 13 | 53.8% | 1.10 | 0.87% | -10.47% | 46.92% | yetersiz örnek |
| S071 | SPX500 1d (^GSPC) | Dış | 17 | 52.9% | 1.41 | 3.98% | -5.86% | 53.69% | yetersiz örnek |
| S073 | BTC 1d | İç | 101 | 28.7% | 1.92 | 389.70% | -56.48% | 486.84% |  |
| S073 | BTC 1d | Dış | 70 | 30.0% | 1.80 | 141.67% | -42.07% | 2.95% |  |
| S073 | BTC 4h | İç | 648 | 25.9% | 1.14 | 44.65% | -72.44% | 486.84% |  |
| S073 | BTC 4h | Dış | 467 | 28.1% | 1.08 | 7.34% | -58.39% | 3.15% |  |
| S073 | ETH 1d | İç | 97 | 24.7% | 1.98 | 617.25% | -68.05% | 1664.23% |  |
| S073 | ETH 1d | Dış | 79 | 31.6% | 1.63 | 195.65% | -53.53% | -41.33% |  |
| S073 | ETH 4h | İç | 629 | 31.8% | 1.41 | 1488.15% | -71.91% | 1664.23% |  |
| S073 | ETH 4h | Dış | 484 | 28.7% | 1.15 | 52.41% | -70.99% | -41.38% |  |
| S073 | XAUUSD 1d (GC=F) | İç | 78 | 23.1% | 0.74 | -25.44% | -33.56% | 36.39% |  |
| S073 | XAUUSD 1d (GC=F) | Dış | 55 | 30.9% | 1.13 | 5.33% | -32.77% | 82.42% |  |
| S073 | Brent 1d (BZ=F) | İç | 72 | 30.6% | 1.40 | 40.42% | -68.95% | 15.83% |  |
| S073 | Brent 1d (BZ=F) | Dış | 74 | 28.4% | 0.77 | -46.12% | -67.00% | 18.61% |  |
| S073 | SPX500 1d (^GSPC) | İç | 58 | 36.2% | 1.02 | -2.57% | -37.09% | 46.92% |  |
| S073 | SPX500 1d (^GSPC) | Dış | 43 | 23.3% | 0.96 | -4.77% | -21.33% | 53.69% |  |
| S074 | BTC 1d | İç | 33 | 48.5% | 4.23 | 1147.52% | -47.17% | 486.84% |  |
| S074 | BTC 1d | Dış | 30 | 33.3% | 2.20 | 130.64% | -40.47% | 2.95% |  |
| S074 | BTC 4h | İç | 225 | 30.2% | 1.66 | 614.30% | -64.04% | 486.84% |  |
| S074 | BTC 4h | Dış | 182 | 31.9% | 1.18 | 32.13% | -51.94% | 3.15% |  |
| S074 | ETH 1d | İç | 34 | 32.4% | 2.46 | 211.67% | -71.84% | 1664.23% |  |
| S074 | ETH 1d | Dış | 26 | 46.2% | 2.49 | 274.48% | -47.86% | -41.33% | yetersiz örnek |
| S074 | ETH 4h | İç | 248 | 27.4% | 1.29 | 108.16% | -63.56% | 1664.23% |  |
| S074 | ETH 4h | Dış | 182 | 26.4% | 1.11 | -9.53% | -69.21% | -41.38% |  |
| S074 | XAUUSD 1d (GC=F) | İç | 26 | 26.9% | 0.91 | -6.43% | -22.73% | 36.39% | yetersiz örnek |
| S074 | XAUUSD 1d (GC=F) | Dış | 12 | 41.7% | 4.87 | 107.54% | -13.91% | 82.42% | yetersiz örnek |
| S074 | Brent 1d (BZ=F) | İç | 25 | 28.0% | 1.39 | 20.56% | -69.19% | 15.83% | yetersiz örnek |
| S074 | Brent 1d (BZ=F) | Dış | 13 | 53.8% | 3.44 | 71.50% | -23.63% | 18.61% | yetersiz örnek |
| S074 | SPX500 1d (^GSPC) | İç | 27 | 37.0% | 1.19 | 5.78% | -37.40% | 46.92% | yetersiz örnek |
| S074 | SPX500 1d (^GSPC) | Dış | 26 | 15.4% | 0.46 | -22.98% | -32.44% | 53.69% | yetersiz örnek |
| S075 | BTC 1d | İç | 101 | 28.7% | 1.92 | 389.70% | -56.48% | 486.84% |  |
| S075 | BTC 1d | Dış | 70 | 30.0% | 1.80 | 141.67% | -42.07% | 2.95% |  |
| S075 | BTC 4h | İç | 648 | 25.9% | 1.14 | 44.65% | -72.44% | 486.84% |  |
| S075 | BTC 4h | Dış | 467 | 28.1% | 1.08 | 7.34% | -58.39% | 3.15% |  |
| S075 | ETH 1d | İç | 97 | 24.7% | 1.98 | 617.25% | -68.05% | 1664.23% |  |
| S075 | ETH 1d | Dış | 79 | 31.6% | 1.63 | 195.65% | -53.53% | -41.33% |  |
| S075 | ETH 4h | İç | 629 | 31.8% | 1.41 | 1488.15% | -71.91% | 1664.23% |  |
| S075 | ETH 4h | Dış | 484 | 28.7% | 1.15 | 52.41% | -70.99% | -41.38% |  |
| S075 | XAUUSD 1d (GC=F) | İç | 78 | 23.1% | 0.74 | -25.44% | -33.56% | 36.39% |  |
| S075 | XAUUSD 1d (GC=F) | Dış | 55 | 30.9% | 1.13 | 5.33% | -32.77% | 82.42% |  |
| S075 | Brent 1d (BZ=F) | İç | 72 | 30.6% | 1.40 | 40.42% | -68.95% | 15.83% |  |
| S075 | Brent 1d (BZ=F) | Dış | 74 | 28.4% | 0.77 | -46.12% | -67.00% | 18.61% |  |
| S075 | SPX500 1d (^GSPC) | İç | 58 | 36.2% | 1.02 | -2.57% | -37.09% | 46.92% |  |
| S075 | SPX500 1d (^GSPC) | Dış | 43 | 23.3% | 0.96 | -4.77% | -21.33% | 53.69% |  |
| S076 | BTC 1d | İç | 0 | - | - | 0.00% | 0.00% | 486.84% | yetersiz örnek |
| S076 | BTC 1d | Dış | 0 | - | - | 0.00% | 0.00% | 2.95% | yetersiz örnek |
| S076 | BTC 4h | İç | 0 | - | - | 0.00% | 0.00% | 486.84% | yetersiz örnek |
| S076 | BTC 4h | Dış | 0 | - | - | 0.00% | 0.00% | 3.15% | yetersiz örnek |
| S076 | ETH 1d | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S076 | ETH 1d | Dış | 0 | - | - | 0.00% | 0.00% | -41.33% | yetersiz örnek |
| S076 | ETH 4h | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S076 | ETH 4h | Dış | 0 | - | - | 0.00% | 0.00% | -41.38% | yetersiz örnek |
| S076 | XAUUSD 1d (GC=F) | İç | 0 | - | - | 0.00% | 0.00% | 36.39% | yetersiz örnek |
| S076 | XAUUSD 1d (GC=F) | Dış | 0 | - | - | 0.00% | 0.00% | 82.42% | yetersiz örnek |
| S076 | Brent 1d (BZ=F) | İç | 0 | - | - | 0.00% | 0.00% | 15.83% | yetersiz örnek |
| S076 | Brent 1d (BZ=F) | Dış | 0 | - | - | 0.00% | 0.00% | 18.61% | yetersiz örnek |
| S076 | SPX500 1d (^GSPC) | İç | 0 | - | - | 0.00% | 0.00% | 46.92% | yetersiz örnek |
| S076 | SPX500 1d (^GSPC) | Dış | 0 | - | - | 0.00% | 0.00% | 53.69% | yetersiz örnek |
| S077 | BTC 1d | İç | 4 | 50.0% | 0.19 | -7.31% | -10.68% | 486.84% | yetersiz örnek |
| S077 | BTC 1d | Dış | 1 | 0.0% | 0.00 | -7.57% | -7.57% | 2.95% | yetersiz örnek |
| S077 | BTC 4h | İç | 15 | 26.7% | 0.29 | -9.04% | -10.62% | 486.84% | yetersiz örnek |
| S077 | BTC 4h | Dış | 12 | 50.0% | 1.52 | 1.19% | -2.16% | 3.15% | yetersiz örnek |
| S077 | ETH 1d | İç | 0 | - | - | 0.00% | 0.00% | 1664.23% | yetersiz örnek |
| S077 | ETH 1d | Dış | 3 | 0.0% | 0.00 | -2.55% | -2.55% | -41.33% | yetersiz örnek |
| S077 | ETH 4h | İç | 15 | 26.7% | 0.22 | -8.67% | -8.67% | 1664.23% | yetersiz örnek |
| S077 | ETH 4h | Dış | 14 | 35.7% | 1.53 | 2.38% | -2.58% | -41.38% | yetersiz örnek |
| S077 | XAUUSD 1d (GC=F) | İç | 1 | 0.0% | 0.00 | -0.70% | -0.72% | 36.39% | yetersiz örnek |
| S077 | XAUUSD 1d (GC=F) | Dış | 0 | - | - | 0.00% | 0.00% | 82.42% | yetersiz örnek |
| S077 | Brent 1d (BZ=F) | İç | 2 | 100.0% | ∞ | 2.67% | -1.66% | 15.83% | yetersiz örnek |
| S077 | Brent 1d (BZ=F) | Dış | 0 | - | - | 0.00% | 0.00% | 18.61% | yetersiz örnek |
| S077 | SPX500 1d (^GSPC) | İç | 0 | - | - | 0.00% | 0.00% | 46.92% | yetersiz örnek |
| S077 | SPX500 1d (^GSPC) | Dış | 1 | 100.0% | ∞ | 0.77% | 0.00% | 53.69% | yetersiz örnek |
| S078 | BTC 1d | İç | 14 | 28.6% | 5.45 | 339.89% | -57.65% | 486.84% | yetersiz örnek |
| S078 | BTC 1d | Dış | 10 | 40.0% | 2.63 | 73.57% | -34.48% | 2.95% | yetersiz örnek |
| S078 | BTC 4h | İç | 95 | 21.1% | 1.54 | 112.73% | -75.24% | 486.84% |  |
| S078 | BTC 4h | Dış | 80 | 26.2% | 2.05 | 205.75% | -45.54% | 3.15% |  |
| S078 | ETH 1d | İç | 19 | 15.8% | 6.09 | 109.10% | -87.12% | 1664.23% | yetersiz örnek |
| S078 | ETH 1d | Dış | 15 | 40.0% | 3.61 | 314.60% | -54.28% | -41.33% | yetersiz örnek |
| S078 | ETH 4h | İç | 102 | 21.6% | 1.88 | 288.16% | -67.98% | 1664.23% |  |
| S078 | ETH 4h | Dış | 82 | 24.4% | 2.29 | 497.39% | -45.48% | -41.38% |  |
| S078 | XAUUSD 1d (GC=F) | İç | 15 | 33.3% | 1.01 | -1.33% | -25.24% | 36.39% | yetersiz örnek |
| S078 | XAUUSD 1d (GC=F) | Dış | 4 | 75.0% | 28.81 | 148.21% | -17.71% | 82.42% | yetersiz örnek |
| S078 | Brent 1d (BZ=F) | İç | 12 | 41.7% | 2.33 | 43.25% | -66.99% | 15.83% | yetersiz örnek |
| S078 | Brent 1d (BZ=F) | Dış | 15 | 13.3% | 0.07 | -55.07% | -55.90% | 18.61% | yetersiz örnek |
| S078 | SPX500 1d (^GSPC) | İç | 14 | 21.4% | 1.52 | 11.85% | -26.49% | 46.92% | yetersiz örnek |
| S078 | SPX500 1d (^GSPC) | Dış | 4 | 0.0% | 0.00 | -9.14% | -22.91% | 53.69% | yetersiz örnek |
| S079 | BTC 1d | İç | 33 | 48.5% | 4.23 | 1147.52% | -47.17% | 486.84% |  |
| S079 | BTC 1d | Dış | 30 | 33.3% | 2.20 | 130.64% | -40.47% | 2.95% |  |
| S079 | BTC 4h | İç | 225 | 30.2% | 1.66 | 614.30% | -64.04% | 486.84% |  |
| S079 | BTC 4h | Dış | 182 | 31.9% | 1.18 | 32.13% | -51.94% | 3.15% |  |
| S079 | ETH 1d | İç | 34 | 32.4% | 2.46 | 211.67% | -71.84% | 1664.23% |  |
| S079 | ETH 1d | Dış | 26 | 46.2% | 2.49 | 274.48% | -47.86% | -41.33% | yetersiz örnek |
| S079 | ETH 4h | İç | 248 | 27.4% | 1.29 | 108.16% | -63.56% | 1664.23% |  |
| S079 | ETH 4h | Dış | 182 | 26.4% | 1.11 | -9.53% | -69.21% | -41.38% |  |
| S079 | XAUUSD 1d (GC=F) | İç | 26 | 26.9% | 0.91 | -6.43% | -22.73% | 36.39% | yetersiz örnek |
| S079 | XAUUSD 1d (GC=F) | Dış | 12 | 41.7% | 4.87 | 107.54% | -13.91% | 82.42% | yetersiz örnek |
| S079 | Brent 1d (BZ=F) | İç | 25 | 28.0% | 1.39 | 20.56% | -69.19% | 15.83% | yetersiz örnek |
| S079 | Brent 1d (BZ=F) | Dış | 13 | 53.8% | 3.44 | 71.50% | -23.63% | 18.61% | yetersiz örnek |
| S079 | SPX500 1d (^GSPC) | İç | 27 | 37.0% | 1.19 | 5.78% | -37.40% | 46.92% | yetersiz örnek |
| S079 | SPX500 1d (^GSPC) | Dış | 26 | 15.4% | 0.46 | -22.98% | -32.44% | 53.69% | yetersiz örnek |
| S080 | BTC 1d | İç | 131 | 27.5% | 1.35 | 60.69% | -73.20% | 486.84% |  |
| S080 | BTC 1d | Dış | 94 | 39.4% | 1.63 | 105.64% | -31.35% | 2.95% |  |
| S080 | BTC 4h | İç | 855 | 26.2% | 1.06 | 2.59% | -69.54% | 486.84% |  |
| S080 | BTC 4h | Dış | 620 | 26.9% | 1.04 | -5.60% | -54.82% | 3.15% |  |
| S080 | ETH 1d | İç | 134 | 34.3% | 1.41 | 106.38% | -50.37% | 1664.23% |  |
| S080 | ETH 1d | Dış | 104 | 26.0% | 1.49 | 79.91% | -50.60% | -41.33% |  |
| S080 | ETH 4h | İç | 835 | 27.8% | 1.18 | 160.09% | -52.28% | 1664.23% |  |
| S080 | ETH 4h | Dış | 708 | 25.1% | 1.10 | 25.23% | -59.83% | -41.38% |  |
| S080 | XAUUSD 1d (GC=F) | İç | 93 | 37.6% | 1.26 | 15.56% | -15.91% | 36.39% |  |
| S080 | XAUUSD 1d (GC=F) | Dış | 78 | 42.3% | 1.04 | 0.53% | -27.62% | 82.42% |  |
| S080 | Brent 1d (BZ=F) | İç | 91 | 34.1% | 2.16 | 161.60% | -35.89% | 15.83% |  |
| S080 | Brent 1d (BZ=F) | Dış | 82 | 28.0% | 1.08 | -3.98% | -40.45% | 18.61% |  |
| S080 | SPX500 1d (^GSPC) | İç | 103 | 30.1% | 0.87 | -11.31% | -24.49% | 46.92% |  |
| S080 | SPX500 1d (^GSPC) | Dış | 81 | 33.3% | 0.65 | -18.13% | -22.70% | 53.69% |  |
| S081 | BTC 1d | İç | 14 | 42.9% | 4.47 | 385.52% | -49.93% | 486.84% | yetersiz örnek |
| S081 | BTC 1d | Dış | 17 | 29.4% | 3.04 | 176.95% | -37.80% | 2.95% | yetersiz örnek |
| S081 | BTC 4h | İç | 138 | 20.3% | 1.72 | 172.32% | -65.40% | 486.84% |  |
| S081 | BTC 4h | Dış | 101 | 29.7% | 2.15 | 314.30% | -37.91% | 3.15% |  |
| S081 | ETH 1d | İç | 20 | 35.0% | 5.87 | 686.06% | -69.23% | 1664.23% | yetersiz örnek |
| S081 | ETH 1d | Dış | 16 | 37.5% | 2.93 | 234.55% | -59.47% | -41.33% | yetersiz örnek |
| S081 | ETH 4h | İç | 147 | 18.4% | 1.44 | 41.51% | -74.10% | 1664.23% |  |
| S081 | ETH 4h | Dış | 108 | 20.4% | 1.57 | 138.23% | -59.84% | -41.38% |  |
| S081 | XAUUSD 1d (GC=F) | İç | 18 | 44.4% | 2.40 | 29.67% | -16.41% | 36.39% | yetersiz örnek |
| S081 | XAUUSD 1d (GC=F) | Dış | 7 | 57.1% | 10.03 | 114.65% | -17.71% | 82.42% | yetersiz örnek |
| S081 | Brent 1d (BZ=F) | İç | 11 | 54.5% | 5.64 | 152.26% | -54.30% | 15.83% | yetersiz örnek |
| S081 | Brent 1d (BZ=F) | Dış | 18 | 27.8% | 0.31 | -37.36% | -47.82% | 18.61% | yetersiz örnek |
| S081 | SPX500 1d (^GSPC) | İç | 20 | 15.0% | 1.15 | -4.35% | -35.81% | 46.92% | yetersiz örnek |
| S081 | SPX500 1d (^GSPC) | Dış | 5 | 60.0% | 7.65 | 42.61% | -15.22% | 53.69% | yetersiz örnek |
| S082 | BTC 1d | İç | 29 | 51.7% | 5.20 | 1170.75% | -44.13% | 486.84% | yetersiz örnek |
| S082 | BTC 1d | Dış | 21 | 47.6% | 4.22 | 337.89% | -36.75% | 2.95% | yetersiz örnek |
| S082 | BTC 4h | İç | 213 | 19.7% | 1.10 | -26.49% | -81.79% | 486.84% |  |
| S082 | BTC 4h | Dış | 141 | 30.5% | 1.51 | 116.48% | -46.52% | 3.15% |  |
| S082 | ETH 1d | İç | 27 | 48.1% | 8.70 | 2945.13% | -67.14% | 1664.23% | yetersiz örnek |
| S082 | ETH 1d | Dış | 24 | 33.3% | 2.51 | 234.40% | -65.49% | -41.33% | yetersiz örnek |
| S082 | ETH 4h | İç | 209 | 27.8% | 1.50 | 375.92% | -52.35% | 1664.23% |  |
| S082 | ETH 4h | Dış | 151 | 25.8% | 1.49 | 173.07% | -52.08% | -41.38% |  |
| S082 | XAUUSD 1d (GC=F) | İç | 22 | 27.3% | 0.75 | -11.67% | -25.95% | 36.39% | yetersiz örnek |
| S082 | XAUUSD 1d (GC=F) | Dış | 8 | 25.0% | 3.50 | 47.96% | -26.53% | 82.42% | yetersiz örnek |
| S082 | Brent 1d (BZ=F) | İç | 21 | 42.9% | 3.31 | 182.35% | -48.04% | 15.83% | yetersiz örnek |
| S082 | Brent 1d (BZ=F) | Dış | 17 | 35.3% | 0.82 | -19.09% | -43.70% | 18.61% | yetersiz örnek |
| S082 | SPX500 1d (^GSPC) | İç | 21 | 19.0% | 0.69 | -15.65% | -35.00% | 46.92% | yetersiz örnek |
| S082 | SPX500 1d (^GSPC) | Dış | 12 | 33.3% | 1.41 | 6.47% | -18.17% | 53.69% | yetersiz örnek |
| S083 | BTC 1d | İç | 204 | 29.4% | 1.31 | 91.72% | -59.42% | 486.84% |  |
| S083 | BTC 1d | Dış | 158 | 31.6% | 1.40 | 93.54% | -48.30% | 2.95% |  |
| S083 | BTC 4h | İç | 1283 | 24.9% | 0.97 | -71.99% | -92.79% | 486.84% |  |
| S083 | BTC 4h | Dış | 953 | 24.6% | 0.88 | -73.44% | -81.86% | 3.15% |  |
| S083 | ETH 1d | İç | 228 | 27.6% | 1.13 | -37.49% | -82.83% | 1664.23% |  |
| S083 | ETH 1d | Dış | 162 | 29.0% | 1.17 | 3.34% | -67.29% | -41.33% |  |
| S083 | ETH 4h | İç | 1286 | 27.5% | 1.06 | -21.62% | -86.28% | 1664.23% |  |
| S083 | ETH 4h | Dış | 954 | 27.9% | 1.04 | -20.65% | -67.68% | -41.38% |  |
| S083 | XAUUSD 1d (GC=F) | İç | 144 | 27.8% | 0.75 | -31.63% | -44.42% | 36.39% |  |
| S083 | XAUUSD 1d (GC=F) | Dış | 88 | 31.8% | 1.17 | 12.46% | -30.75% | 82.42% |  |
| S083 | Brent 1d (BZ=F) | İç | 129 | 34.1% | 1.69 | 175.90% | -50.59% | 15.83% |  |
| S083 | Brent 1d (BZ=F) | Dış | 100 | 26.0% | 0.84 | -39.97% | -54.65% | 18.61% |  |
| S083 | SPX500 1d (^GSPC) | İç | 152 | 30.3% | 0.71 | -43.62% | -65.87% | 46.92% |  |
| S083 | SPX500 1d (^GSPC) | Dış | 106 | 32.1% | 0.86 | -13.03% | -26.06% | 53.69% |  |
| S084 | BTC 1d | İç | 151 | 27.8% | 1.38 | 100.36% | -63.82% | 486.84% |  |
| S084 | BTC 1d | Dış | 103 | 30.1% | 1.42 | 65.29% | -43.99% | 2.95% |  |
| S084 | BTC 4h | İç | 920 | 26.4% | 1.01 | -38.47% | -73.57% | 486.84% |  |
| S084 | BTC 4h | Dış | 654 | 30.1% | 1.02 | -15.08% | -68.35% | 3.15% |  |
| S084 | ETH 1d | İç | 152 | 30.9% | 1.40 | 133.95% | -65.77% | 1664.23% |  |
| S084 | ETH 1d | Dış | 109 | 27.5% | 1.40 | 73.31% | -57.64% | -41.33% |  |
| S084 | ETH 4h | İç | 897 | 28.9% | 1.14 | 95.25% | -72.36% | 1664.23% |  |
| S084 | ETH 4h | Dış | 655 | 27.8% | 1.05 | -10.37% | -57.03% | -41.38% |  |
| S084 | XAUUSD 1d (GC=F) | İç | 91 | 36.3% | 0.97 | -3.49% | -23.03% | 36.39% |  |
| S084 | XAUUSD 1d (GC=F) | Dış | 55 | 36.4% | 1.20 | 7.95% | -18.55% | 82.42% |  |
| S084 | Brent 1d (BZ=F) | İç | 95 | 30.5% | 1.31 | 28.80% | -51.96% | 15.83% |  |
| S084 | Brent 1d (BZ=F) | Dış | 65 | 23.1% | 0.75 | -33.57% | -44.18% | 18.61% |  |
| S084 | SPX500 1d (^GSPC) | İç | 64 | 29.7% | 0.40 | -33.58% | -39.84% | 46.92% |  |
| S084 | SPX500 1d (^GSPC) | Dış | 53 | 28.3% | 0.70 | -12.70% | -14.98% | 53.69% |  |
| S085 | BTC 1d | İç | 83 | 42.2% | 2.24 | 393.67% | -52.54% | 486.84% |  |
| S085 | BTC 1d | Dış | 63 | 39.7% | 1.23 | 6.71% | -40.89% | 2.95% |  |
| S085 | BTC 4h | İç | 600 | 37.5% | 0.97 | -43.77% | -71.38% | 486.84% |  |
| S085 | BTC 4h | Dış | 430 | 39.1% | 0.96 | -24.86% | -46.09% | 3.15% |  |
| S085 | ETH 1d | İç | 78 | 55.1% | 4.01 | 4637.77% | -36.21% | 1664.23% |  |
| S085 | ETH 1d | Dış | 67 | 47.8% | 1.06 | -13.47% | -71.28% | -41.33% |  |
| S085 | ETH 4h | İç | 637 | 42.5% | 1.17 | 112.53% | -45.40% | 1664.23% |  |
| S085 | ETH 4h | Dış | 433 | 40.9% | 1.06 | 2.04% | -48.03% | -41.38% |  |
| S085 | XAUUSD 1d (GC=F) | İç | 78 | 43.6% | 0.70 | -18.12% | -28.70% | 36.39% |  |
| S085 | XAUUSD 1d (GC=F) | Dış | 43 | 58.1% | 2.04 | 48.20% | -12.62% | 82.42% |  |
| S085 | Brent 1d (BZ=F) | İç | 61 | 41.0% | 1.33 | 18.78% | -51.79% | 15.83% |  |
| S085 | Brent 1d (BZ=F) | Dış | 37 | 40.5% | 1.04 | -2.97% | -32.02% | 18.61% |  |
| S085 | SPX500 1d (^GSPC) | İç | 53 | 41.5% | 0.90 | -10.42% | -23.88% | 46.92% |  |
| S085 | SPX500 1d (^GSPC) | Dış | 44 | 61.4% | 1.50 | 15.52% | -12.22% | 53.69% |  |
| S086 | BTC 1d | İç | 31 | 48.4% | 5.82 | 1354.58% | -42.45% | 486.84% |  |
| S086 | BTC 1d | Dış | 23 | 43.5% | 3.55 | 293.52% | -44.68% | 2.95% | yetersiz örnek |
| S086 | BTC 4h | İç | 240 | 20.8% | 1.13 | -13.58% | -79.50% | 486.84% |  |
| S086 | BTC 4h | Dış | 162 | 31.5% | 1.59 | 175.60% | -50.71% | 3.15% |  |
| S086 | ETH 1d | İç | 27 | 44.4% | 6.54 | 1879.82% | -65.46% | 1664.23% | yetersiz örnek |
| S086 | ETH 1d | Dış | 27 | 33.3% | 2.46 | 279.53% | -63.35% | -41.33% | yetersiz örnek |
| S086 | ETH 4h | İç | 226 | 27.4% | 1.40 | 237.69% | -63.23% | 1664.23% |  |
| S086 | ETH 4h | Dış | 172 | 27.9% | 1.64 | 367.20% | -46.77% | -41.38% |  |
| S086 | XAUUSD 1d (GC=F) | İç | 28 | 25.0% | 0.72 | -13.61% | -28.62% | 36.39% | yetersiz örnek |
| S086 | XAUUSD 1d (GC=F) | Dış | 13 | 30.8% | 4.47 | 96.27% | -24.61% | 82.42% | yetersiz örnek |
| S086 | Brent 1d (BZ=F) | İç | 25 | 36.0% | 3.00 | 180.11% | -49.34% | 15.83% | yetersiz örnek |
| S086 | Brent 1d (BZ=F) | Dış | 24 | 25.0% | 0.61 | -33.56% | -45.29% | 18.61% | yetersiz örnek |
| S086 | SPX500 1d (^GSPC) | İç | 26 | 34.6% | 1.27 | 8.46% | -26.09% | 46.92% | yetersiz örnek |
| S086 | SPX500 1d (^GSPC) | Dış | 13 | 46.2% | 2.13 | 17.62% | -13.83% | 53.69% | yetersiz örnek |
| S087 | BTC 1d | İç | 7 | 42.9% | 13.17 | 881.15% | -53.14% | 486.84% | yetersiz örnek |
| S087 | BTC 1d | Dış | 5 | 40.0% | 7.30 | 94.04% | -36.50% | 2.95% | yetersiz örnek |
| S087 | BTC 4h | İç | 53 | 20.8% | 4.44 | 831.91% | -49.90% | 486.84% |  |
| S087 | BTC 4h | Dış | 38 | 26.3% | 3.93 | 493.69% | -32.36% | 3.15% |  |
| S087 | ETH 1d | İç | 8 | 37.5% | 23.17 | 1343.96% | -57.20% | 1664.23% | yetersiz örnek |
| S087 | ETH 1d | Dış | 10 | 10.0% | 0.34 | -48.00% | -74.01% | -41.33% | yetersiz örnek |
| S087 | ETH 4h | İç | 57 | 21.1% | 2.97 | 595.75% | -66.42% | 1664.23% |  |
| S087 | ETH 4h | Dış | 44 | 25.0% | 3.35 | 728.79% | -46.77% | -41.38% |  |
| S087 | XAUUSD 1d (GC=F) | İç | 6 | 33.3% | 1.75 | 6.31% | -23.18% | 36.39% | yetersiz örnek |
| S087 | XAUUSD 1d (GC=F) | Dış | 1 | 100.0% | ∞ | 86.09% | -33.90% | 82.42% | yetersiz örnek |
| S087 | Brent 1d (BZ=F) | İç | 6 | 50.0% | 3.24 | 32.50% | -34.32% | 15.83% | yetersiz örnek |
| S087 | Brent 1d (BZ=F) | Dış | 7 | 14.3% | 0.12 | -26.91% | -37.77% | 18.61% | yetersiz örnek |
| S087 | SPX500 1d (^GSPC) | İç | 8 | 25.0% | 1.75 | 12.35% | -28.52% | 46.92% | yetersiz örnek |
| S087 | SPX500 1d (^GSPC) | Dış | 4 | 0.0% | 0.00 | -10.63% | -25.57% | 53.69% | yetersiz örnek |
| S090 | BTC 1d | İç | 62 | 30.6% | 1.70 | 117.35% | -77.01% | 486.84% |  |
| S090 | BTC 1d | Dış | 42 | 33.3% | 1.57 | 54.07% | -55.83% | 2.95% |  |
| S090 | BTC 4h | İç | 415 | 25.5% | 1.20 | 71.50% | -82.96% | 486.84% |  |
| S090 | BTC 4h | Dış | 294 | 29.9% | 1.40 | 200.37% | -43.40% | 3.15% |  |
| S090 | ETH 1d | İç | 66 | 31.8% | 2.16 | 290.62% | -62.21% | 1664.23% |  |
| S090 | ETH 1d | Dış | 33 | 33.3% | 3.15 | 646.62% | -41.49% | -41.33% |  |
| S090 | ETH 4h | İç | 395 | 28.4% | 1.19 | 55.18% | -85.89% | 1664.23% |  |
| S090 | ETH 4h | Dış | 321 | 29.3% | 1.36 | 249.20% | -66.63% | -41.38% |  |
| S090 | XAUUSD 1d (GC=F) | İç | 41 | 31.7% | 0.94 | -5.11% | -21.47% | 36.39% |  |
| S090 | XAUUSD 1d (GC=F) | Dış | 28 | 25.0% | 1.59 | 28.18% | -23.28% | 82.42% | yetersiz örnek |
| S090 | Brent 1d (BZ=F) | İç | 38 | 31.6% | 2.02 | 116.50% | -54.30% | 15.83% |  |
| S090 | Brent 1d (BZ=F) | Dış | 44 | 27.3% | 0.91 | -26.58% | -44.95% | 18.61% |  |
| S090 | SPX500 1d (^GSPC) | İç | 35 | 40.0% | 0.95 | -7.59% | -24.60% | 46.92% |  |
| S090 | SPX500 1d (^GSPC) | Dış | 23 | 30.4% | 1.38 | 10.44% | -14.25% | 53.69% | yetersiz örnek |
| S091 | BTC 1d | İç | 98 | 44.9% | 1.41 | 90.84% | -65.43% | 486.84% |  |
| S091 | BTC 1d | Dış | 70 | 45.7% | 1.22 | 19.53% | -37.38% | 2.95% |  |
| S091 | BTC 4h | İç | 607 | 43.8% | 1.07 | 13.47% | -40.15% | 486.84% |  |
| S091 | BTC 4h | Dış | 428 | 40.9% | 0.92 | -31.60% | -50.77% | 3.15% |  |
| S091 | ETH 1d | İç | 87 | 57.5% | 1.79 | 323.48% | -56.67% | 1664.23% |  |
| S091 | ETH 1d | Dış | 64 | 51.6% | 1.02 | -12.21% | -44.36% | -41.33% |  |
| S091 | ETH 4h | İç | 630 | 46.2% | 1.08 | 15.40% | -58.90% | 1664.23% |  |
| S091 | ETH 4h | Dış | 429 | 42.7% | 1.02 | -11.88% | -52.70% | -41.38% |  |
| S091 | XAUUSD 1d (GC=F) | İç | 79 | 40.5% | 0.63 | -26.15% | -32.31% | 36.39% |  |
| S091 | XAUUSD 1d (GC=F) | Dış | 54 | 61.1% | 1.32 | 18.60% | -29.19% | 82.42% |  |
| S091 | Brent 1d (BZ=F) | İç | 60 | 45.0% | 1.50 | 39.09% | -37.55% | 15.83% |  |
| S091 | Brent 1d (BZ=F) | Dış | 41 | 46.3% | 1.26 | 12.99% | -29.47% | 18.61% |  |
| S091 | SPX500 1d (^GSPC) | İç | 59 | 47.5% | 0.74 | -19.20% | -26.16% | 46.92% |  |
| S091 | SPX500 1d (^GSPC) | Dış | 49 | 57.1% | 1.18 | 5.45% | -10.47% | 53.69% |  |
| S092 | BTC 1d | İç | 41 | 24.4% | 3.60 | 325.19% | -70.55% | 486.84% |  |
| S092 | BTC 1d | Dış | 41 | 14.6% | 2.08 | 83.67% | -44.97% | 2.95% |  |
| S092 | BTC 4h | İç | 201 | 17.4% | 2.95 | 2772.43% | -52.38% | 486.84% |  |
| S092 | BTC 4h | Dış | 233 | 13.3% | 1.50 | 87.75% | -51.72% | 3.15% |  |
| S092 | ETH 1d | İç | 31 | 19.4% | 8.04 | 988.25% | -68.30% | 1664.23% |  |
| S092 | ETH 1d | Dış | 25 | 28.0% | 2.40 | 104.89% | -57.72% | -41.33% | yetersiz örnek |
| S092 | ETH 4h | İç | 255 | 16.9% | 2.63 | 2628.77% | -53.16% | 1664.23% |  |
| S092 | ETH 4h | Dış | 179 | 22.9% | 2.75 | 1189.28% | -41.77% | -41.38% |  |
| S092 | XAUUSD 1d (GC=F) | İç | 58 | 8.6% | 0.41 | -35.71% | -48.98% | 36.39% |  |
| S092 | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 1.69 | 4.99% | -12.03% | 82.42% | yetersiz örnek |
| S092 | Brent 1d (BZ=F) | İç | 25 | 28.0% | 3.17 | 125.57% | -59.34% | 15.83% | yetersiz örnek |
| S092 | Brent 1d (BZ=F) | Dış | 43 | 14.0% | 0.42 | -42.03% | -44.31% | 18.61% |  |
| S092 | SPX500 1d (^GSPC) | İç | 36 | 19.4% | 1.55 | 14.80% | -27.77% | 46.92% |  |
| S092 | SPX500 1d (^GSPC) | Dış | 14 | 35.7% | 2.13 | 15.08% | -13.51% | 53.69% | yetersiz örnek |
| S093 | BTC 1d | İç | 47 | 38.3% | 3.10 | 1115.39% | -53.78% | 486.84% |  |
| S093 | BTC 1d | Dış | 39 | 35.9% | 3.07 | 424.80% | -36.91% | 2.95% |  |
| S093 | BTC 4h | İç | 340 | 25.6% | 1.43 | 363.43% | -69.51% | 486.84% |  |
| S093 | BTC 4h | Dış | 276 | 29.3% | 1.20 | 48.38% | -51.30% | 3.15% |  |
| S093 | ETH 1d | İç | 45 | 40.0% | 3.42 | 2457.41% | -66.94% | 1664.23% |  |
| S093 | ETH 1d | Dış | 41 | 31.7% | 2.23 | 387.45% | -70.36% | -41.33% |  |
| S093 | ETH 4h | İç | 369 | 25.5% | 1.14 | -5.35% | -71.38% | 1664.23% |  |
| S093 | ETH 4h | Dış | 312 | 22.8% | 0.90 | -73.42% | -90.50% | -41.38% |  |
| S093 | XAUUSD 1d (GC=F) | İç | 40 | 27.5% | 1.08 | 1.57% | -25.40% | 36.39% |  |
| S093 | XAUUSD 1d (GC=F) | Dış | 27 | 33.3% | 2.72 | 77.16% | -15.40% | 82.42% | yetersiz örnek |
| S093 | Brent 1d (BZ=F) | İç | 41 | 26.8% | 1.88 | 99.50% | -73.84% | 15.83% |  |
| S093 | Brent 1d (BZ=F) | Dış | 30 | 33.3% | 1.11 | -3.65% | -41.53% | 18.61% |  |
| S093 | SPX500 1d (^GSPC) | İç | 28 | 53.6% | 2.62 | 63.39% | -22.23% | 46.92% | yetersiz örnek |
| S093 | SPX500 1d (^GSPC) | Dış | 27 | 29.6% | 1.29 | 7.66% | -17.99% | 53.69% | yetersiz örnek |
| S094 | BTC 1d | İç | 12 | 16.7% | 0.28 | -44.06% | -56.20% | 486.84% | yetersiz örnek |
| S094 | BTC 1d | Dış | 10 | 10.0% | 0.69 | -22.54% | -40.04% | 2.95% | yetersiz örnek |
| S094 | BTC 4h | İç | 59 | 20.3% | 1.48 | 34.50% | -67.38% | 486.84% |  |
| S094 | BTC 4h | Dış | 62 | 24.2% | 2.48 | 188.58% | -49.34% | 3.15% |  |
| S094 | ETH 1d | İç | 12 | 16.7% | 8.94 | 498.65% | -76.81% | 1664.23% | yetersiz örnek |
| S094 | ETH 1d | Dış | 9 | 44.4% | 3.94 | 141.78% | -56.14% | -41.33% | yetersiz örnek |
| S094 | ETH 4h | İç | 74 | 17.6% | 2.92 | 309.81% | -67.74% | 1664.23% |  |
| S094 | ETH 4h | Dış | 45 | 24.4% | 3.10 | 328.59% | -49.51% | -41.38% |  |
| S094 | XAUUSD 1d (GC=F) | İç | 17 | 11.8% | 0.60 | -11.98% | -34.57% | 36.39% | yetersiz örnek |
| S094 | XAUUSD 1d (GC=F) | Dış | 2 | 0.0% | 0.00 | -9.84% | -11.07% | 82.42% | yetersiz örnek |
| S094 | Brent 1d (BZ=F) | İç | 6 | 33.3% | 2.35 | 22.31% | -27.84% | 15.83% | yetersiz örnek |
| S094 | Brent 1d (BZ=F) | Dış | 12 | 8.3% | 0.94 | -6.57% | -39.53% | 18.61% | yetersiz örnek |
| S094 | SPX500 1d (^GSPC) | İç | 10 | 20.0% | 1.84 | 13.80% | -29.62% | 46.92% | yetersiz örnek |
| S094 | SPX500 1d (^GSPC) | Dış | 4 | 25.0% | 2.21 | 7.51% | -8.87% | 53.69% | yetersiz örnek |
| S095 | BTC 1d | İç | 14 | 21.4% | 4.07 | 111.82% | -65.68% | 486.84% | yetersiz örnek |
| S095 | BTC 1d | Dış | 10 | 10.0% | 0.69 | -22.54% | -40.04% | 2.95% | yetersiz örnek |
| S095 | BTC 4h | İç | 60 | 20.0% | 1.52 | 46.15% | -67.44% | 486.84% |  |
| S095 | BTC 4h | Dış | 64 | 21.9% | 2.27 | 159.96% | -52.34% | 3.15% |  |
| S095 | ETH 1d | İç | 14 | 14.3% | 6.44 | 264.30% | -76.81% | 1664.23% | yetersiz örnek |
| S095 | ETH 1d | Dış | 10 | 40.0% | 3.08 | 113.69% | -61.23% | -41.33% | yetersiz örnek |
| S095 | ETH 4h | İç | 77 | 15.6% | 2.96 | 485.29% | -73.23% | 1664.23% |  |
| S095 | ETH 4h | Dış | 44 | 25.0% | 3.46 | 456.58% | -49.51% | -41.38% |  |
| S095 | XAUUSD 1d (GC=F) | İç | 18 | 11.1% | 0.52 | -15.43% | -37.13% | 36.39% | yetersiz örnek |
| S095 | XAUUSD 1d (GC=F) | Dış | 2 | 0.0% | 0.00 | -9.84% | -11.07% | 82.42% | yetersiz örnek |
| S095 | Brent 1d (BZ=F) | İç | 7 | 28.6% | 1.64 | 12.20% | -33.81% | 15.83% | yetersiz örnek |
| S095 | Brent 1d (BZ=F) | Dış | 12 | 8.3% | 0.94 | -6.57% | -39.53% | 18.61% | yetersiz örnek |
| S095 | SPX500 1d (^GSPC) | İç | 10 | 20.0% | 1.84 | 13.80% | -29.62% | 46.92% | yetersiz örnek |
| S095 | SPX500 1d (^GSPC) | Dış | 6 | 16.7% | 1.39 | 3.12% | -12.60% | 53.69% | yetersiz örnek |
| S096 | BTC 1d | İç | 14 | 21.4% | 4.07 | 111.82% | -65.68% | 486.84% | yetersiz örnek |
| S096 | BTC 1d | Dış | 10 | 10.0% | 0.69 | -22.54% | -40.04% | 2.95% | yetersiz örnek |
| S096 | BTC 4h | İç | 60 | 20.0% | 1.52 | 46.15% | -67.44% | 486.84% |  |
| S096 | BTC 4h | Dış | 64 | 21.9% | 2.27 | 159.96% | -52.34% | 3.15% |  |
| S096 | ETH 1d | İç | 14 | 14.3% | 6.44 | 264.30% | -76.81% | 1664.23% | yetersiz örnek |
| S096 | ETH 1d | Dış | 10 | 40.0% | 3.08 | 113.69% | -61.23% | -41.33% | yetersiz örnek |
| S096 | ETH 4h | İç | 77 | 15.6% | 2.96 | 485.29% | -73.23% | 1664.23% |  |
| S096 | ETH 4h | Dış | 44 | 25.0% | 3.46 | 456.58% | -49.51% | -41.38% |  |
| S096 | XAUUSD 1d (GC=F) | İç | 18 | 11.1% | 0.52 | -15.43% | -37.13% | 36.39% | yetersiz örnek |
| S096 | XAUUSD 1d (GC=F) | Dış | 2 | 0.0% | 0.00 | -9.84% | -11.07% | 82.42% | yetersiz örnek |
| S096 | Brent 1d (BZ=F) | İç | 7 | 28.6% | 1.64 | 12.20% | -33.81% | 15.83% | yetersiz örnek |
| S096 | Brent 1d (BZ=F) | Dış | 12 | 8.3% | 0.94 | -6.57% | -39.53% | 18.61% | yetersiz örnek |
| S096 | SPX500 1d (^GSPC) | İç | 10 | 20.0% | 1.84 | 13.80% | -29.62% | 46.92% | yetersiz örnek |
| S096 | SPX500 1d (^GSPC) | Dış | 6 | 16.7% | 1.39 | 3.12% | -12.60% | 53.69% | yetersiz örnek |
| S097 | BTC 1d | İç | 31 | 45.2% | 4.17 | 665.80% | -46.81% | 486.84% |  |
| S097 | BTC 1d | Dış | 31 | 32.3% | 2.63 | 244.19% | -49.38% | 2.95% |  |
| S097 | BTC 4h | İç | 270 | 21.9% | 1.20 | 25.74% | -79.68% | 486.84% |  |
| S097 | BTC 4h | Dış | 182 | 29.7% | 1.40 | 118.19% | -42.87% | 3.15% |  |
| S097 | ETH 1d | İç | 27 | 51.9% | 7.53 | 3328.51% | -63.54% | 1664.23% | yetersiz örnek |
| S097 | ETH 1d | Dış | 33 | 30.3% | 2.13 | 245.06% | -63.12% | -41.33% |  |
| S097 | ETH 4h | İç | 265 | 26.8% | 1.12 | -21.08% | -77.85% | 1664.23% |  |
| S097 | ETH 4h | Dış | 204 | 21.6% | 1.16 | 6.97% | -65.39% | -41.38% |  |
| S097 | XAUUSD 1d (GC=F) | İç | 26 | 26.9% | 0.90 | -5.93% | -22.63% | 36.39% | yetersiz örnek |
| S097 | XAUUSD 1d (GC=F) | Dış | 15 | 33.3% | 2.92 | 65.44% | -24.09% | 82.42% | yetersiz örnek |
| S097 | Brent 1d (BZ=F) | İç | 31 | 35.5% | 2.13 | 116.80% | -49.12% | 15.83% |  |
| S097 | Brent 1d (BZ=F) | Dış | 20 | 30.0% | 0.88 | -15.84% | -40.37% | 18.61% | yetersiz örnek |
| S097 | SPX500 1d (^GSPC) | İç | 28 | 35.7% | 1.82 | 34.21% | -24.79% | 46.92% | yetersiz örnek |
| S097 | SPX500 1d (^GSPC) | Dış | 17 | 41.2% | 1.61 | 11.46% | -19.34% | 53.69% | yetersiz örnek |
| S099 | BTC 1d | İç | 7 | 28.6% | 5.85 | 216.80% | -62.99% | 486.84% | yetersiz örnek |
| S099 | BTC 1d | Dış | 3 | 33.3% | 3.10 | 26.21% | -15.44% | 2.95% | yetersiz örnek |
| S099 | BTC 4h | İç | 39 | 23.1% | 4.70 | 493.27% | -52.71% | 486.84% |  |
| S099 | BTC 4h | Dış | 39 | 15.4% | 1.03 | -4.82% | -41.59% | 3.15% |  |
| S099 | ETH 1d | İç | 7 | 0.0% | 0.00 | -59.85% | -66.63% | 1664.23% | yetersiz örnek |
| S099 | ETH 1d | Dış | 7 | 14.3% | 0.71 | -24.87% | -63.82% | -41.33% | yetersiz örnek |
| S099 | ETH 4h | İç | 29 | 37.9% | 2.85 | 301.08% | -55.23% | 1664.23% | yetersiz örnek |
| S099 | ETH 4h | Dış | 31 | 16.1% | 1.03 | -7.95% | -56.28% | -41.38% |  |
| S099 | XAUUSD 1d (GC=F) | İç | 6 | 0.0% | 0.00 | -16.37% | -19.21% | 36.39% | yetersiz örnek |
| S099 | XAUUSD 1d (GC=F) | Dış | 3 | 33.3% | 0.65 | -3.51% | -14.83% | 82.42% | yetersiz örnek |
| S099 | Brent 1d (BZ=F) | İç | 7 | 42.9% | 4.43 | 56.03% | -38.52% | 15.83% | yetersiz örnek |
| S099 | Brent 1d (BZ=F) | Dış | 5 | 0.0% | 0.00 | -21.67% | -35.94% | 18.61% | yetersiz örnek |
| S099 | SPX500 1d (^GSPC) | İç | 4 | 25.0% | 0.75 | -6.69% | -22.46% | 46.92% | yetersiz örnek |
| S099 | SPX500 1d (^GSPC) | Dış | 2 | 50.0% | 7.41 | 24.81% | -11.62% | 53.69% | yetersiz örnek |
| S100 | BTC 1d | İç | 45 | 35.6% | 2.70 | 406.62% | -45.00% | 486.84% |  |
| S100 | BTC 1d | Dış | 40 | 32.5% | 1.63 | 55.57% | -37.93% | 2.95% |  |
| S100 | BTC 4h | İç | 331 | 32.6% | 1.18 | 56.39% | -62.43% | 486.84% |  |
| S100 | BTC 4h | Dış | 246 | 32.1% | 1.21 | 47.52% | -34.53% | 3.15% |  |
| S100 | ETH 1d | İç | 52 | 38.5% | 2.10 | 383.54% | -44.46% | 1664.23% |  |
| S100 | ETH 1d | Dış | 43 | 34.9% | 1.78 | 142.58% | -41.20% | -41.33% |  |
| S100 | ETH 4h | İç | 333 | 32.4% | 1.22 | 98.82% | -69.13% | 1664.23% |  |
| S100 | ETH 4h | Dış | 240 | 30.4% | 1.53 | 311.92% | -41.94% | -41.38% |  |
| S100 | XAUUSD 1d (GC=F) | İç | 41 | 31.7% | 0.95 | -3.68% | -19.11% | 36.39% |  |
| S100 | XAUUSD 1d (GC=F) | Dış | 29 | 41.4% | 1.48 | 15.26% | -23.09% | 82.42% | yetersiz örnek |
| S100 | Brent 1d (BZ=F) | İç | 42 | 38.1% | 1.55 | 34.17% | -47.60% | 15.83% |  |
| S100 | Brent 1d (BZ=F) | Dış | 29 | 10.3% | 0.59 | -40.54% | -42.45% | 18.61% | yetersiz örnek |
| S100 | SPX500 1d (^GSPC) | İç | 43 | 34.9% | 0.98 | -2.96% | -17.06% | 46.92% |  |
| S100 | SPX500 1d (^GSPC) | Dış | 34 | 38.2% | 0.66 | -7.66% | -17.72% | 53.69% |  |
