# Strategy spec format (one JSON object per line, file spec/partiN.jsonl)

Context: Binance USDT-M perpetual futures, symbols BTC ETH SOL XRP BNB TRX, tested on 15m, 1h, 4h, 1d bars (UTC).
Owner's APPROVED global criteria (apply them, do not change):
- "N gün/hafta/ay" in a rule = N bars of the tested timeframe (except below). "3 yükseliş haftası" = 3 candles.
- "önceki gün yüksek/düşük/kapanış", pivots, Camarilla = the real previous UTC day (00:00 UTC boundary). Classic floor pivot; Camarilla book formula.
- "N günün en yükseği/düşüğü" (for closes-based breakouts) = highest/lowest CLOSE of N bars, unless the book says high/low.
- If the book gives no stop/target: stop = 1.5 x ATR(14) from entry, target = 2R. If the book says "exit on opposite signal" use that instead.
- No short mirror: trade only the direction(s) the book states.
- Same strategy signals again while in position: add to position (pyramiding; engine handles the cap).
- Where the book gives no order type: entry at market at the signal bar's close ("kapanis").

Fields:
{
 "kural_no": "3042",
 "kod": "PA_3042",                      # always PA_<kural_no>
 "kitap": "...", "sayfa": "...",
 "stil": "breakout|pullback|trend_takip|momentum|ortalamaya_donus|sahte_kirilim",
 "kodlanabilir": true,                 # false only if it truly cannot be made mechanical even with standard TA criteria
 "neden_kodlanamaz": "",
 "yon": "long|short|both",
 "giris_tipi": "kapanis|stop|limit",   # kapanis = market at signal bar close; stop/limit = pending order at a price, placed after signal bar close
 "emir_gecerlilik_bar": 1,             # pending order lifetime in bars (only for stop/limit)
 "giris_long": "precise algorithmic condition evaluated at bar close, using only bars <= current (no look-ahead). Name every indicator with its exact parameters, e.g. 'close[t] > max(high[t-20..t-1])'",
 "giris_short": "... or empty",
 "seviye_long": "price formula of the pending order (stop/limit only), e.g. 'H4 of previous UTC day'",
 "seviye_short": "",
 "stop": "exact formula, e.g. 'entry - 1.5*ATR14[t]' or 'min(low[t-2..t])' or 'yok'",
 "hedef": "exact formula, e.g. 'entry + 2*(entry-stop)' or 'yok'",
 "cikis": "extra exit condition at bar close or 'yok' (e.g. 'opposite signal', 'close < SMA20')",
 "filtre": "extra condition that must also be true for entry, or 'yok'",
 "parametreler": {"N": 40},
 "fable_ekleri": [ {"kriter": "lookback for swing low", "deger": "5 bars", "gerekce": "standard TA convention: ..."} ],
 "kitap_ozeti": "one sentence: what the book literally says (Turkish)"
}

Rules for filling: everything the book states must be used as stated. Anything missing that is NEEDED for mechanical code is added by you using standard, widely-accepted technical-analysis conventions (e.g. RSI 14, SMA/EMA common periods, swing = 2/5-bar fractal pivot, ATR 14, Bollinger 20/2, 'trend up' = close > SMA200 or higher highs/higher lows as the book implies). EVERY added criterion goes into fable_ekleri with a short reason. Never add filters/thresholds that are not needed to make the rule mechanical. Do not optimise. Formulas must be unambiguous enough that a programmer can code them without any interpretation.
