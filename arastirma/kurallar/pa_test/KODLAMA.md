# Coding brief (Sonnet)
Base dir: /tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/d1  (run python from here)
Read: pa_kitap/ortak.py (indicators + bos_sinyal template), pa_kitap/motor.py docstring (execution rules), pa_kitap/stratejiler/pa_ornek.py (example).

For each spec line with "kodlanabilir": true in your spec file, create pa_kitap/stratejiler/pa_<kural_no>.py:
```python
"""<kitap> s.<sayfa> — <kitap_ozeti>
Fable ekleri: <one line per fable_ekleri item>"""
from ..ortak import *
META = {"kod": "PA_<kural_no>", "kural_no": "<kural_no>", "yon": "<yon>", "giris_tipi": "<kapanis|stop|limit>", "gecerlilik": <emir_gecerlilik_bar or 1>, "stil": "<stil>"}
def sinyal(df):
    s = bos_sinyal(df)
    ...  # fill s["long"], s["short"], s["seviye_long"/"seviye_short"] (pending order price, only for stop/limit),
         # s["stop_long"/"stop_short"], s["hedef_long"/"hedef_short"] (ABSOLUTE prices, computed from the expected entry:
         # close for 'kapanis', the order level for stop/limit), s["cik_long"/"cik_short"] (bool exit at close)
    return s
```
Rules:
- Implement the spec EXACTLY (giris, seviye, stop, hedef, cikis, filtre, parametreler). No own ideas, no extra filters, no optimisation. If the spec is ambiguous, pick the most literal reading and note it in your report.
- NO look-ahead: only bars <= t. Use ortak.py helpers (gunluk/klasik_pivot/camarilla for previous UTC day, fraktal_tepe/dip for swings, donchian = previous n bars excluding current). Vectorised pandas preferred; a plain python loop is OK if needed.
- Signal columns must be boolean (fillna(False)); NaN indicators -> no signal.
- Only set the directions in "yon". "Opposite signal exit" = set cik_long when short condition is true (and vice versa) even for one-directional rules if the spec says so; the engine already closes the opposite side when a 'both' strategy reverses.
- 'yok' stop/hedef -> leave NaN.
- Do not edit ortak.py or motor.py. If you need a new helper, put it inside your strategy file.
Check: after writing, run `python3 kontrol.py <your kural_no list...>` (prints signal counts and errors on BTCUSDT 4h and 15m). Fix every error. A strategy with 0 signals: re-check the code against the spec; if still 0 it is fine, report it.
Report (short): files written, kodlanabilir=false skipped (kural_no), zero-signal ones, any ambiguity decisions (one line each).
- Pending-order lifetime given in time (e.g. 16 hours) instead of bars: put META["gecerlilik_dk"] = minutes (e.g. 960); the runner converts to bars per timeframe. Timeframe restrictions in the spec filtre (e.g. "only 15m/1h"): implement by returning an all-False signal when the bar spacing (df.index[1]-df.index[0]) is not allowed, and add META["tf"] = ["15m","1h"].
- Volume column is df.v (contract volume of the bar).
- Pyramiding: the engine adds a unit on EVERY bar the signal is True (cap 3). For state-type conditions (e.g. close > close[t-80], true for many bars) where the spec says no pyramiding / position is a state, set META["max_birim"] = 1. Otherwise leave the default.
