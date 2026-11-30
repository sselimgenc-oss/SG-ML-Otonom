# Güncel rakamlar (tek doğru cümle; sayılar koddan doğrulanır: `tests/test_guncel_rakamlar.py`)

**Risk (30.11 sahip kararı, kâğıt = canlı): işlem başı %1, kaldıraç 3, notional ≤ 2 × kasa; hesap geneli aynı yön tavanı 0,20, küme aynı yön tavanları kripto 0,06 / hisse 0,06 / emtia 0,04, açık risk 0,20, günlük kayıp 0,08, en çok 20 pozisyon.**

**43 enstrüman (19 kripto, 20 hisse, 4 emtia), 3 giriş zaman dilimi (1s/4s/1g), 38 kurulum, 18 fikir grubu, 111 kol (kol = kurulum × zaman dilimi: 1s 38 + 4s 37 + 1g 36; enstrüman çarpan değil), etiket = kazandı/kaybetti (net R > 0), model girdisi 63.**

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
