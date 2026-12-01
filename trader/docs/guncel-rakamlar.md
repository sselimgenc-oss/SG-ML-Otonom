# Güncel rakamlar (tek doğru cümle; sayılar koddan doğrulanır: `tests/test_guncel_rakamlar.py`)

**Risk (01.12 akşam sahip kararı, kâğıt ≠ canlı): KÂĞIT işlem başı %1, kaldıraç 3, günlük kayıp 0,20; CANLI (ayrı temkinli set) işlem başı %1, kaldıraç 3, günlük kayıp 0,08 (kaldıraç 01.12 gece 5 → 3: kâğıt = canlı). İkisinde ortak: notional ≤ 2 × kasa; hesap geneli aynı yön tavanı 0,20, küme aynı yön tavanları kripto 0,20 / hisse 0,20 / emtia 0,10, açık risk 0,20, en çok 50 pozisyon, evren aynı 107 çift. ML1 risk bantları kâğıtta: eşik 0,50/0,60/0,70 → %0,5/%1,0/%1,5, tavan %1,5.**

**107 enstrüman (50 kripto, 50 hisse, 7 emtia), 2 giriş zaman dilimi (4s/1g; 1s kolları 01.12 gece kaldırıldı), 37 kurulum, 18 fikir grubu, 73 kol (kol = kurulum × zaman dilimi: 4s 37 + 1g 36; enstrüman çarpan değil), etiket = kazandı/kaybetti (net R > 0), model girdisi 63.**

15 dk yalnız karar/çıkış kadansıdır; 15 dk GİRİŞ kolu yoktur. Eski belgelerdeki "44 enstrüman", "4 zaman dilimi / 15dk giriş", "4 aile" ifadeleri tarihçedir.

## 18 grup → 4 üst aile (`trader_ml.ml1.groups.UST_AILE`; yalnız yalın model ölçümü ve belgeler; etkin modelin girdisi değil)

| üst aile | gruplar |
|---|---|
| TREND | PULLBACK_1LEG, PULLBACK_2LEG, TREND_BREAKOUT, SQUEEZE_BREAK, MA_CROSS, MA_TREND_FLIP |
| DONUS | RANGE_EDGE, FALSE_BREAK, OSC_REVERSAL, BAND_VWAP |
| FIYAT_HAREKETI | LEVEL_RETEST, CHART_CONT, CHART_REVERSAL, CHANNEL_TLINE, SD_ZONE |
| MUM | CANDLE_PIN, CANDLE_ENGULF, CANDLE_INSIDE |

## 11 aile öneki (kurulum kimliğinin ilk parçası)

IN1, GF1, MF1, PA2, T1, R1, TF1, B1, H2, S1, F1
