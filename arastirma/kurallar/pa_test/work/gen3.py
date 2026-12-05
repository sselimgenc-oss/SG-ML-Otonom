import json
B='/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/d1/'
rows=[json.loads(l) for l in open(B+'girdi/parti3.jsonl')]

def ek(k,d,g): return {"kriter":k,"deger":d,"gerekce":g}
def PIV(N): return (f"Pivot definition (N={N}): bar p is a pivot high if high[p] > max(high[p-{N}..p-1]) and high[p] >= max(high[p+1..p+{N}]); pivot low if low[p] < min(low[p-{N}..p-1]) and low[p] <= min(low[p+1..p+{N}]). A pivot is 'confirmed' (usable) only from bar p+{N} onward (p+{N} <= t). ")
def EPIV(N,what="swing high/low"): return ek(f"definition of {what}", f"{N}-bar fractal pivot (N={N} bars each side), usable only after confirmation at p+{N}", "standard TA swing/fractal convention; confirmation delay prevents look-ahead")
ATR="ATR14 = Wilder ATR(14). "
TICK="tick = instrument minimum price increment (exchange tickSize). "
ETICK=ek("'just above/below' buffer","1 tick (exchange tickSize)","standard convention for 'hemen üstü/altı' with stop orders")
SL_L="entry - 1.5*ATR14[t]"; SL_S="entry + 1.5*ATR14[t]"
SL_B=f"long: {SL_L}; short: {SL_S}"
TP_L="entry + 2*(entry - stop)"; TP_S="entry - 2*(stop - entry)"
TP_B=f"long: {TP_L}; short: {TP_S}"
EDEF=ek("stop/target","stop 1.5*ATR14 (ATR of signal bar t), target 2R","owner's approved global default: book gives no numeric stop/target")
ETP=ek("target","2R","owner's approved global default: book gives no numeric target")
def TLDOWN(N): return (f"TL_down: let p1 < p2 be the two most recent confirmed pivot highs (N={N}); the line exists only if high[p2] < high[p1]; TL_down(x) = high[p1] + (high[p2]-high[p1])*(x-p1)/(p2-p1). ")
def TLUP(N): return (f"TL_up: let q1 < q2 be the two most recent confirmed pivot lows (N={N}); the line exists only if low[q2] > low[q1]; TL_up(x) = low[q1] + (low[q2]-low[q1])*(x-q1)/(q2-q1). ")
def ETL(N): return ek("trend line construction", f"straight line through the two most recent confirmed {N}-bar pivots (highs for a down/resistance line, lows for an up/support line), extended to the current bar", "standard mechanical trend line: a trend line needs two swing points")

S={}
def add(no,**k): S[no]=k

add("3110",yon="long",giris_tipi="kapanis",
 giris_long="close[t] > max(close[t-40..t-1])",
 stop="yok",hedef="yok",cikis="close[t] < min(close[t-20..t-1])",filtre="yok",
 parametreler={"N_giris":40,"N_cikis":20},
 fable_ekleri=[ek("price series of the channel","highest/lowest CLOSE of N bars","owner's approved criterion for N-day high/low"),
  ek("stop/target","none; only the 20-bar channel exit","book defines its own exit (20-day channel exit), so the ATR default is not applied"),
  ek("direction","long only","quote states only the buy signal; no short mirror per owner's criterion")],
 kitap_ozeti="40 günün en yüksek seviyesi alım sinyalidir; çıkış 20 günlük kanal ile yapılır.")

add("11747",yon="both",giris_tipi="kapanis",
 giris_long="close[t] > max(close[t-20..t-1])",
 giris_short="close[t] < min(close[t-20..t-1])",
 stop=SL_B,hedef=TP_B,
 cikis="time exit: at the close of the 20th bar after entry (bars_in_trade == 20), if unrealized PnL < 0 (long: close[t] < entry; short: close[t] > entry) close at market; otherwise keep the position",
 filtre="yok",parametreler={"N":20,"zaman_cikis_bar":20},
 fable_ekleri=[ek("price series","highest/lowest CLOSE of 20 bars","owner's approved criterion"),EDEF,
  ek("'belirli bir vadeden sonra negatife dönerse kapat' period","20 bars after entry, checked once","book states the time exit but gives no number; the rule's own lookback (20) is used")],
 kitap_ozeti="Fiyat 20 günün en yükseğini aşınca al, 20 günün en düşüğünün altına inince sat; stop kullanılır ve belirli vadeden sonra zarardaysa işlem kapatılır.")

add("PA-MUM-05",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=ATR+"Signal bar t is an inside bar: high[t] < high[t-1] and low[t] > low[t-1]. Place a buy-stop and a sell-stop simultaneously (OCO: when one fills the other is cancelled).",
 giris_short="same signal bar as long (inside bar at t); sell-stop side of the OCO pair",
 seviye_long="high[t] + 0.1*ATR14[t]",seviye_short="low[t] - 0.1*ATR14[t]",
 stop="long: low[t] - 0.1*ATR14[t]; short: high[t] + 0.1*ATR14[t]  (t = inside bar)",
 hedef=TP_B,cikis="yok",filtre="yok",
 parametreler={"tampon_atr":0.1,"stop_tampon_atr":0.1,"trend_filtresi":"kapali","NR_N":None},
 fable_ekleri=[ek("entry buffer","0.1*ATR14","catalog default range 0.05-0.1 ATR; upper value chosen, same as the stop buffer"),
  ek("variant tested","plain single inside bar, strict inequality; ii/iii, NR4/NR7 and ioi/oio variants not required","catalog base definition; other variants are optional confirmations"),
  ek("trend filter","off (both directions via OCO)","catalog marks the EMA20>EMA50 higher-TF filter as optional ('açıksa')"),
  ek("order lifetime","1 bar","standard inside-bar breakout: the break must come on the next bar; a new inside bar creates a new signal"),
  ek("target","2R","catalog default alternative (measured move / 2R); 2R is the mechanical one")],
 kitap_ozeti="İç barın üstüne buy-stop, altına sell-stop konur; stop iç barın karşı ucu + 0,1 ATR, hedef 2R.")

add("7885",yon="both",giris_tipi="kapanis",
 giris_long="PDC = close of the previous completed UTC day; AR3 = mean(dayHigh - dayLow) of the last 3 completed UTC days; Lb = PDC + 0.55*AR3. Signal: close[t] >= Lb and (bar t is the first bar of its UTC day or close[t-1] < Lb). On the 1d timeframe PDC = close[t-1], AR3 = mean(high-low of t-3..t-1).",
 giris_short="Ls = PDC - 0.75*AR3 (PDC, AR3 as in long). Signal: close[t] <= Ls and (bar t is the first bar of its UTC day or close[t-1] > Ls).",
 stop="yok",hedef="yok",cikis="opposite signal (long is closed and reversed on the short signal, short on the long signal)",filtre="yok",
 parametreler={"N_aralik":3,"k_long":0.55,"k_short":0.75},
 fable_ekleri=[ek("'3 günlük ortalama günlük aralık' basis","average high-low range of the last 3 completed UTC days","the rule is anchored to the previous day's close, which the owner fixed as the real UTC day; the range must be on the same daily basis to be coherent (a 3-bar intraday range against a daily close would signal constantly)"),
  ek("trigger evaluation","at bar close, first bar of the UTC day that closes beyond the level","owner's criterion: no order type in book -> market at signal bar close; cross condition prevents repeated signals every bar")],
 kitap_ozeti="Piyasa önceki günün kapanışından 3 günlük ortalama aralığın %55'i kadar yükselince long, %75'i kadar düşünce short girilir; zıt sinyalde çıkılır.")

add("PA-YTY-04",yon="both",giris_tipi="kapanis",
 giris_long=ATR+"RH = max(high[t-50..t-1]), RL = min(low[t-50..t-1]); L702 = RH - 0.702*(RH-RL); L786 = RH - 0.786*(RH-RL). Signal: low[t] <= L786 and close[t] > L702 and close[t] >= RL - 0.5*ATR14[t].",
 giris_short="RH, RL as in long; S702 = RL + 0.702*(RH-RL); S786 = RL + 0.786*(RH-RL). Signal: high[t] >= S786 and close[t] < S702 and close[t] <= RH + 0.5*ATR14[t].",
 stop="long: RL - 0.5*ATR14[t]; short: RH + 0.5*ATR14[t]  (RH, RL, ATR frozen at signal bar)",
 hedef="long: RH; short: RL  (frozen at signal bar)",cikis="yok",filtre="yok",
 parametreler={"M":50,"r1":0.702,"r2":0.786,"stop_atr":0.5},
 fable_ekleri=[ek("entry method","market at close of the trigger bar instead of a limit ladder","catalog gives an explicit bar-close trigger (l <= L_0.786 and c > L_0.702); a ladder needs position-split rules the catalog does not give"),
  ek("short side","mirror zone measured from RL","catalog states direction 'her ikisi' but writes the formula only for long"),
  ek("target","opposite range edge (RH / RL)","catalog: 'karşı kenar'; the alternative 'ara destek' is undefined"),
  ek("range window","previous 50 bars excluding the signal bar","catalog default M=50; excluding bar t keeps RH/RL fixed while the bar is evaluated")],
 kitap_ozeti="Range içinde Fibonacci 0,702–0,786 bölgesine inip 0,702 üstünde kapanan barla alınır; stop RL − 0,5 ATR, hedef karşı kenar.")

add("PA-TRD-05",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=ATR+TICK+PIV(5)+"All three at bar t: (1) structure up: last confirmed pivot high > previous confirmed pivot high AND last confirmed pivot low > previous confirmed pivot low; (2) value area touch: EMA20[t] > EMA50[t] and low[t] <= EMA20[t] and close[t] > EMA50[t]; (3) trigger candle, either bullish engulfing (close[t-1] < open[t-1], close[t] > open[t], open[t] <= close[t-1], close[t] >= open[t-1]) or bullish pin bar ((min(open[t],close[t]) - low[t]) >= 2*abs(close[t]-open[t]) and (high[t] - max(open[t],close[t])) <= abs(close[t]-open[t]) and high[t] > low[t]).",
 giris_short="Mirror: (1) last confirmed pivot high < previous AND last confirmed pivot low < previous; (2) EMA20[t] < EMA50[t] and high[t] >= EMA20[t] and close[t] < EMA50[t]; (3) bearish engulfing (close[t-1] > open[t-1], close[t] < open[t], open[t] >= close[t-1], close[t] <= open[t-1]) or bearish pin bar ((high[t] - max(open[t],close[t])) >= 2*abs(close[t]-open[t]) and (min(open[t],close[t]) - low[t]) <= abs(close[t]-open[t]) and high[t] > low[t]).",
 seviye_long="high[t] + 1 tick",seviye_short="low[t] - 1 tick",
 stop="long: min(low[t], EMA50[t]) - 1.0*ATR14[t]; short: max(high[t], EMA50[t]) + 1.0*ATR14[t]",
 hedef="long: high of the most recent confirmed pivot high if it is > entry, else entry + 2*(entry-stop); short: low of the most recent confirmed pivot low if it is < entry, else entry - 2*(stop-entry)",
 cikis="yok",filtre="yok",parametreler={"pivot_N":5,"ema_hizli":20,"ema_yavas":50,"stop_atr":1.0},
 fable_ekleri=[ek("structure filter (PA-YAP-02 reference)","higher highs + higher lows of 5-bar pivots (mirror for short)","referenced catalog item not supplied; HH/HL is the standard structure definition"),EPIV(5),
  ek("value area","zone between EMA20 and EMA50","catalog allows 'S/R, MA or fib'; the MA zone is the only one fully mechanical without further levels"),
  ek("trigger candle (PA-MUM-01..04 reference)","engulfing or pin bar (wick >= 2x body, opposite wick <= body)","standard definitions of the two most common trigger candles"),
  ek("confluence requirement","all 3 components required","catalog gives no numeric score; 3 of 3 is the literal 'birleşim'"),
  ETICK,ek("target","nearest swing (last confirmed pivot), fallback 2R; no partial exit","catalog: 'yakın swing'; partial exit rule (PA-HDF-05) not supplied"),
  ek("order lifetime","1 bar","standard for trigger-candle stop entries")],
 kitap_ozeti="Yapı filtresi + değer alanı (S/R, MA veya fib) + tetikleyici mum birlikte olduğunda tetikleyici mumun ucu dışına stop emriyle girilir; stop değer alanı dışı − 1 ATR, hedef yakın swing.")

add("PA-MUM-03",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=ATR+TICK+"Context: min(low[t-1],low[t]) == min(low[t-9..t]). Pattern A (piercing): close[t-1] < open[t-1] and close[t] > open[t] and close[t] > (open[t-1]+close[t-1])/2 and close[t] < open[t-1]. Pattern B (tweezer bottom): abs(low[t]-low[t-1]) <= 0.10*ATR14[t] and close[t] > close[t-1] and close[t] > open[t]. Signal = context and (A or B).",
 giris_short="Context: max(high[t-1],high[t]) == max(high[t-9..t]). Pattern A (dark cloud cover): close[t-1] > open[t-1] and close[t] < open[t] and close[t] < (open[t-1]+close[t-1])/2 and close[t] > open[t-1]. Pattern B (tweezer top): abs(high[t]-high[t-1]) <= 0.10*ATR14[t] and close[t] < close[t-1] and close[t] < open[t]. Signal = context and (A or B).",
 seviye_long="high[t] + 1 tick",seviye_short="low[t] - 1 tick",
 stop="long: min(low[t-1],low[t]) - 1.0*ATR14[t]; short: max(high[t-1],high[t]) + 1.0*ATR14[t]",
 hedef="long: high of the most recent confirmed 5-bar pivot high (pivot p: high[p] > max(high[p-5..p-1]) and high[p] >= max(high[p+1..p+5]), p+5 <= t) if it is > entry, else entry + 2*(entry-stop); short: low of the most recent confirmed 5-bar pivot low if it is < entry, else entry - 2*(stop-entry)",
 cikis="yok",filtre="yok",parametreler={"cimbiz_tol_atr":0.10,"stop_atr":1.0,"baglam_bar":10,"pivot_N":5},
 fable_ekleri=[ek("'trend sonu' context","pattern extreme is the lowest low (highest high) of the last 10 bars","catalog states the regime 'trend sonu' without a formula; a reversal candle must occur at a recent extreme (standard candlestick requirement)"),
  ek("stop reference","pattern extreme -/+ 1 ATR","catalog: '1×ATR altı'; measured from the low/high of the 2-bar pattern"),
  ek("target","last confirmed 5-bar swing, fallback 2R","catalog: 'swing'; PA-STP-02 not supplied"),
  ek("order lifetime","1 bar","standard for candle-pattern stop entries"),
  ek("extra confirmation (PA-MUM-06)","not applied","only 'recommended' by the catalog and not supplied")],
 kitap_ozeti="Delici / cımbız dibi (short: kara bulut / cımbız tepe) sonrası sinyal barının ucunun bir tik ötesine stop emri; stop 1 ATR, hedef swing.")

add("1579",yon="short",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_short=TICK+PIV(5)+"Signal bar t: (a) downtrend: close[t] < EMA50[t] and EMA50[t] < EMA50[t-5]; (b) volatility contraction: (high[t]-low[t]) == min(high[i]-low[i] for i in t-3..t) (NR4); (c) no positive divergence: NOT( low[q2] < low[q1] and RSI14[q2] > RSI14[q1] ), where q1 < q2 are the two most recent confirmed pivot lows.",
 seviye_short="low[t] - 1 tick",
 stop="high[t] + 1 tick",hedef=TP_S,cikis="yok",filtre="yok",
 parametreler={"ema":50,"ema_egim_bar":5,"NR":4,"rsi":14,"pivot_N":5},
 fable_ekleri=[ek("'sağlam düşüş trendi'","close < EMA50 and EMA50 lower than 5 bars ago","common trend definition; no number in book"),
  ek("'pozitif ayrışma'","RSI14 bullish divergence on the last two confirmed 5-bar pivot lows","RSI(14) is the standard divergence oscillator"),
  ek("'oynaklıkta geçici daralma' bar","NR4 (narrowest range of the last 4 bars)","standard short-term contraction definition"),
  ETICK,ek("stop variant","signal bar high (first variant in book), not previous bar high","book offers both; the first/tighter one is the base case"),ETP,
  ek("order lifetime","1 bar","'günün' low refers to the signal bar; the order is valid for the next bar only")],
 kitap_ozeti="Ayrışma olmayan sağlam düşüş trendinde konsolidasyon duraksamasında günün en düşüğünün hemen altına satış emri, stop günün en yükseğinin hemen üstüne.")

add("15160",yon="long",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=TICK+"PL = min(low[t-20..t-1]); pPL = index of the most recent bar in t-20..t-1 with low == PL. Signal: low[t] < PL and pPL <= t-4.",
 seviye_long="PL + 1 tick (if the next bar opens at or above the level, fill at that open)",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"N":20,"min_onceki_dip_bar":4},
 fable_ekleri=[ETICK,ek("order lifetime","1 bar after the signal bar","Turtle Soup convention: entry on the day of the new low or the next day"),EDEF,
  ek("20-day low series","LOW prices","book says 'en düşük seviyeler / önceki düşük seviyenin altına' i.e. price lows")],
 kitap_ozeti="Turtle Soup long: fiyat 20 günün yeni dibini yapar, önceki dip en az 4 gün öncedir; önceki dibin hemen üstüne buy-stop konur.")

add("2159",yon="long",giris_tipi="kapanis",
 giris_long="close[t] > max(close[t-52..t-1])",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"N":52},
 fable_ekleri=[ek("52 hafta","52 bars of the tested timeframe, highest CLOSE","owner's approved criteria (N hafta = N bar; N-period high = highest close)"),
  ek("'büyüme hissesi' selection","dropped","not applicable to the fixed crypto symbol list"),EDEF],
 kitap_ozeti="Yeni 52 haftalık zirveye ulaşan büyüme hisseleri satın alınır.")

add("2424",yon="long",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+"H1/H2 = highs of the most recent / previous confirmed pivot highs; L1/L2 = lows of the most recent / previous confirmed pivot lows. Entry A (retest of broken zone): there is a breakout bar i0 with t-10 <= i0 < t, close[i0] > R and close[i0-1] <= R, where R = high of the most recent pivot high confirmed at i0; all close[i0..t] >= R; low[t] <= R + 0.25*ATR14[t] and close[t] > R; no earlier bar in i0+1..t-1 satisfied this (first retest). Entry B (higher low confirmed): a pivot low is confirmed exactly at bar t (pivot at t-5) with L1 > L2, and H1 > H2. Signal = A or B.",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"retest_tol_atr":0.25,"retest_pencere":10},
 fable_ekleri=[EPIV(5),ek("'kırılan bölge'","last confirmed swing high that price closed above","standard broken-resistance definition"),
  ek("retest tolerance / window","0.25*ATR14, within 10 bars of the breakout","usual retest band and window"),
  ek("'yükseliş eğilimi'","structure: break of a swing high (A) or higher high + higher low (B)","the book is structure based; no indicator is named"),EDEF],
 kitap_ozeti="Yükseliş eğiliminde kırılan bölgenin yeniden testinde veya daha yüksek bir dip teyit edildiğinde girilir.")

add("3160",yon="both",giris_tipi="kapanis",
 giris_long=PIV(5)+"SH = high of the most recent confirmed pivot high. Signal: close[t] > SH and close[t-1] <= SH.",
 giris_short="SL = low of the most recent confirmed pivot low. Signal: close[t] < SL and close[t-1] >= SL.",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"pivot_N":5},
 fable_ekleri=[EPIV(5,"'son yüksek / son düşük seviye'"),ek("short trigger price","close below the swing low (same as the long side)","book says 'fiyatlar' for the short; close is used symmetrically to avoid intrabar ambiguity"),EDEF],
 kitap_ozeti="Kapanışlar son yüksek seviyenin üzerine çıktığında long, fiyatlar son düşük seviyenin altına düştüğünde short girilir.")

add("15836",yon="long",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+"R = high of the most recent confirmed pivot high. Signal: close[t-1] <= R and close[t] > R + 0.2*ATR14[t-1] and (close[t]-open[t]) >= 1.5*ATR14[t-1].",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"govde_atr":1.5,"tampon_atr":0.2},
 fable_ekleri=[EPIV(5,"resistance level"),ek("'büyük, çarpıcı mum'","bullish body >= 1.5*ATR14 of the previous bar","common wide-range-bar threshold"),
  ek("'çok üzerinde kapanır'","close > R + 0.2*ATR14","minimal buffer to express 'well above'"),EDEF],
 kitap_ozeti="Gerçek breakout'ta büyük, çarpıcı bir mum direnç seviyesinin çok üzerinde kapanır.")

add("3752",yon="short",giris_tipi="kapanis",
 giris_short=TICK+PIV(3)+"C = most recent confirmed pivot high (index pc); B = most recent confirmed pivot low with index pb < pc; A = most recent confirmed pivot high with index pa < pb; require high[pc] < high[pa]. Signal: t > pc, close[t] < low[pb], and all close[pc..t-1] >= low[pb] (first violation of B after C).",
 stop="high[pc] + 1 tick",hedef=TP_S,cikis="yok",filtre="yok",parametreler={"pivot_N":3},
 fable_ekleri=[EPIV(3,"points A, B, C"),ek("A-B-C geometry","A = swing high, B = swing low, C = lower swing high (high[C] < high[A])","standard 1-2-3 / ABC top; the quote sells the break of B with stop above C"),
  ek("'ihlal'","close below B","owner's criterion: no order type -> signal at bar close"),ETICK,ETP],
 kitap_ozeti="C noktasından sonraki düşüşte B seviyesi ihlal edilince satılır, stop C noktasının üzerine konur.")

add("16070",yon="long",giris_tipi="kapanis",
 giris_long=PIV(3)+"B = most recent confirmed pivot high (index pb); A = most recent confirmed pivot low with index pa < pb (must exist). Signal: close[t] > high[pb] and close[t-1] <= high[pb].",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":3},
 fable_ekleri=[EPIV(3,"AB swing (A low, B high)"),ek("breakout confirmation","close above B's high","owner's criterion: no order type -> signal at bar close"),EDEF],
 kitap_ozeti="Giriş noktası AB salınımının yükseklerinin üzerinde kırılmadır.")

add("4141",yon="short",giris_tipi="kapanis",
 giris_short=ATR+PIV(5)+"p1 = most recent confirmed pivot high; strong resistance exists if another confirmed pivot high p0 with t-100 <= p0 < p1 has abs(high[p0]-high[p1]) <= 0.2*ATR14[t]; R = max(high[p0], high[p1]) (if several p0 qualify use the most recent). Signal: high[t] >= R - 0.2*ATR14[t] and close[t] < R.",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tol_atr":0.2,"arama_bar":100,"min_dokunus":2},
 fable_ekleri=[EPIV(5,"resistance"),ek("'güçlü direnç'","at least 2 swing highs within 0.2*ATR14 of each other in the last 100 bars","a level is conventionally 'strong' when tested at least twice"),
  ek("'karşılaştığında'","bar high reaches within 0.2*ATR14 of R and closes below R","touch-and-reject is the standard mechanical form"),EDEF],
 kitap_ozeti="Fiyat güçlü bir direnç seviyesiyle karşılaştığında ortalamaya dönüş beklentisiyle short açılır.")

add("17122",yon="both",giris_tipi="kapanis",
 giris_long=PIV(3)+"HTF map: 15m->1h, 1h->4h, 4h->1d, 1d->1w (weeks start Monday 00:00 UTC); only HTF bars fully closed at or before the close of bar t are used. BOS up on a series = close crosses above the high of that series' most recent confirmed pivot high (close[k] > SH and close[k-1] <= SH); BOS down = mirror with pivot low. HTF bias = direction of the most recent BOS on the HTF series. Signal: HTF bias is up and a BOS up occurs on the tested timeframe at bar t.",
 giris_short="HTF bias is down and a BOS down occurs on the tested timeframe at bar t (definitions as in long).",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"pivot_N":3,"htf":{"15m":"1h","1h":"4h","4h":"1d","1d":"1w"}},
 fable_ekleri=[ek("BOS definition","close beyond the last confirmed 3-bar pivot","standard break-of-structure definition"),
  ek("LTF/HTF pair","tested timeframe = LTF; HTF = next standard timeframe up","book says LTF without numbers; ~4-6x is the usual multi-timeframe ratio"),
  ek("trade direction","direction of the last HTF BOS","book takes LTF BOS only as confirmation; direction must come from HTF structure"),EDEF],
 kitap_ozeti="Tüm girişler LTF BOS'tan yapılır; ek onay için LTF'de BOS görülene kadar beklenir.")

add("4565",yon="long",giris_tipi="stop",emir_gecerlilik_bar=3,
 giris_long=TICK+"Signal bar t is NR7: (high[t]-low[t]) == min(high[i]-low[i] for i in t-6..t).",
 seviye_long="high[t] + 1 tick",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"NR":7,"gecerlilik":3},
 fable_ekleri=[ek("'farkın (aralığın) azaldığı gün'","NR7: narrowest high-low range of the last 7 bars","most widely used narrow-range day definition (Crabel)"),EDEF],
 kitap_ozeti="Sonraki üç seansta, aralığın daraldığı günün en yükseğinin bir tık üzerine alım stopu konur.")

add("12474",yon="long",giris_tipi="kapanis",
 giris_long=ATR+"RH = max(high[t-20..t-1]), RL = min(low[t-20..t-1]). Signal: low[t] <= RL + 0.2*ATR14[t] and close[t] >= RL.",
 stop=SL_L,hedef="RH - 0.2*ATR14[t]  (RH and ATR frozen at signal bar)",cikis="yok",
 filtre="ADX14[t] < 25 (Wilder ADX, sideways market)",parametreler={"N":20,"tol_atr":0.2,"adx":14,"adx_esik":25},
 fable_ekleri=[ek("range bounds","highest high / lowest low of the previous 20 bars","standard range definition"),
  ek("'yaklaştığında'","within 0.2*ATR14 of the bound","minimal tolerance for 'approach'"),
  ek("'yatay trend'","ADX(14) < 25","standard non-trending threshold; book requires a sideways market"),
  ek("stop","1.5*ATR14 below entry","owner's default; book only says 'until a breakout occurs' (a close below RL also blocks new entries)")],
 kitap_ozeti="Yatay trendde fiyat aralığın alt sınırına yaklaşınca alınır, üst sınıra yaklaşınca satılır; kırılma olana dek tekrarlanır.")

add("13117",yon="long",giris_tipi="kapanis",
 giris_long="Previous UTC day volume profile from that day's 15m bars: 100 equal price bins between the day's low and high; each 15m bar's volume goes to the bin containing its typical price (h+l+c)/3; POC = bin with max volume; expand from POC adding, one at a time, whichever adjacent bin (above or below) has more volume (tie: above) until >= 70% of day volume; VAH = upper edge of the highest included bin. VWAP = sum(tp*vol)/sum(vol) of the tested timeframe's bars from 00:00 UTC of the current day up to t. Signal: close[t] > VAH and close[t-1] > VAH and close[t-2] <= VAH and close[t] > VWAP[t]; bars t-1 and t in the same UTC day.",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="only timeframes 15m and 1h (signal needs several intraday bars inside one UTC day); skip on 4h and 1d",
 parametreler={"deger_alani":0.70,"bin":100,"kabul_kapanis":2},
 fable_ekleri=[ek("VAH calculation","70% value area of the previous UTC day's volume profile, built from 15m bars","standard value-area method; 70% is the market-profile convention"),
  ek("'kabul'","2 consecutive closes above VAH","common acceptance definition"),
  ek("VWAP","session VWAP anchored at 00:00 UTC; close must be above it","'VWAP'ın geri kazanılması' = price back above session VWAP"),
  ek("stop run / O-U FTR structure","not coded","discretionary description of one example trade, no rule given"),EDEF],
 kitap_ozeti="Önceki günün VAH'ı üzerinde kırılma ve kabul, 30 dakikalık stop avı, VWAP'ın geri kazanılması (örnek işlem anlatımı).")

add("13390",yon="both",giris_tipi="kapanis",
 giris_long=ATR+TICK+"Williams fractals: fractal high at p if high[p] > max(high[p-2],high[p-1],high[p+1],high[p+2]); fractal low at p if low[p] < min(low[p-2],low[p-1],low[p+1],low[p+2]); usable from p+2 <= t. FH = high of the most recent confirmed fractal high, FL = low of the most recent confirmed fractal low. Signal: close[t] > FH and close[t-1] <= FH and close[t] > open[t] and abs(close[t]-open[t]) >= 0.8*(high[t]-low[t]) and (high[t]-low[t]) >= 1.0*ATR14[t-1].",
 giris_short="close[t] < FL and close[t-1] >= FL and close[t] < open[t] and abs(close[t]-open[t]) >= 0.8*(high[t]-low[t]) and (high[t]-low[t]) >= 1.0*ATR14[t-1].",
 stop="long: FL - 1 tick; short: FH + 1 tick  (FH, FL frozen at signal bar)",hedef=TP_B,cikis="yok",filtre="yok",
 parametreler={"fraktal":"Williams 5 bar","govde_oran":0.8,"aralik_atr":1.0},
 fable_ekleri=[ek("fractal","Williams 5-bar fractal; 'fraktalın sınırları' = last fractal high and last fractal low","standard fractal definition; the book speaks of two boundaries and a width"),
  ek("'güçlü, kör uçlu mum'","body >= 80% of range and range >= 1*ATR14","marubozu-like candle convention"),
  ek("entry order","market at signal bar close","book: limit order 'hemen fiyatın önüne' = practically at current price"),ETICK,ETP],
 kitap_ozeti="Güçlü, tercihen kör uçlu bir mum fraktal sınırının ötesinde kapanınca girilir; stop fraktalın diğer sınırının hemen arkasına konur.")

add("6207",yon="both",giris_tipi="kapanis",
 giris_long=ATR+"CH = max(high[t-20..t-1]), CL = min(low[t-20..t-1]); congestion if (CH - CL) <= 3.0*ATR14[t-1]. Signal: congestion and close[t] > CH.",
 giris_short="congestion (as in long) and close[t] < CL.",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"N":20,"bant_atr":3.0},
 fable_ekleri=[ek("congestion area","previous 20 bars whose total high-low span <= 3*ATR14","standard box/consolidation definition; a 20-bar random walk spans ~4 ATR, so 3 ATR marks a tight range"),
  ek("breakout","close outside the box, in the direction of the break","owner's criterion (signal at close); book: buy or sell signal"),EDEF],
 kitap_ozeti="Fiyat sıkışma (tıkanıklık) alanından çıktığında bu bir alım veya satım sinyalidir.")

add("7017",yon="long",giris_tipi="limit",emir_gecerlilik_bar=20,
 giris_long=PIV(5)+"L = most recent confirmed pivot low (index pl); H = most recent confirmed pivot high with index ph < pl (the high before the pullback low). Signal bar t: t > pl, close[t] > high[ph], and all close[pl..t-1] <= high[ph] (first close above H). Cancel the pending order if any bar closes below low[pl].",
 seviye_long="high[ph]",
 stop="low[pl]",hedef="entry + 1.5*(high[ph] - low[pl])",cikis="yok",filtre="yok",parametreler={"pivot_N":5,"hedef_carpan":1.5},
 fable_ekleri=[EPIV(5,"'önceki yüksek' and 'en görünür düşük'"),
  ek("order lifetime","20 bars after the breakout close","book waits for a new high then a return; a finite window is needed"),
  ek("'yeni zirvenin oluşmasını bekle'","implicit: price is above H after the breakout close and must come back to fill the limit","makes the wait mechanical without an extra pattern")],
 kitap_ozeti="Geri çekilme dibinden önceki zirve kırılıp yeni zirve oluştuktan sonra fiyat geri dönerken önceki zirveye alım emri, en görünür dibe stop; hedef zirve-dip mesafesinin 1,5 katı.")

add("13618",yon="both",giris_tipi="stop",emir_gecerlilik_bar=16,
 giris_long="Signal bar = the bar that closes at 02:00 UTC (every day). BH = max(high), BL = min(low) of all bars with open time in [18:00 UTC previous day, 02:00 UTC). ATRd = Wilder ATR(14) on UTC daily bars, last completed day. Place buy-stop and sell-stop as OCO. Order lifetime 16 hours (until 18:00 UTC): 64 bars on 15m, 16 bars on 1h.",
 giris_short="same signal bar; sell-stop side of the OCO pair",
 seviye_long="BH + 0.05*ATRd",seviye_short="BL - 0.05*ATRd",
 stop="long: entry - 0.5*ATRd; short: entry + 0.5*ATRd",hedef="long: entry + 1.0*ATRd; short: entry - 1.0*ATRd",
 cikis="yok",filtre="only timeframes 15m and 1h (4h and 1d bars cannot represent the 18:00-02:00 window); skip otherwise",
 parametreler={"pencere_utc":"18:00-02:00","tampon_atr_d":0.05,"stop_atr_d":0.5,"hedef_atr_d":1.0,"emir_gecerlilik_saat":16},
 fable_ekleri=[ek("pip conversion","1 pip = ATR14(daily)/100, so 5 pip = 0.05, 50 pip = 0.5, 100 pip = 1.0 daily ATR","book is written for FX majors whose daily ATR is ~100 pips; keeps the book's 1:2 risk/target ratio on crypto"),
  ek("spread","0","spread/fees are handled by the test engine"),
  ek("order lifetime / OCO","until 18:00 UTC of the same day; opposite order cancelled on fill","standard session-box breakout handling; book gives none"),
  ek("GMT","UTC","equivalent")],
 kitap_ozeti="18:00–02:00 GMT arasının en yükseği +5 pip + spread'e buy-stop, en düşüğü −5 pip − spread'e sell-stop; kâr hedefi 100 pip, stop 50 pip.")

add("13776",yon="long",giris_tipi="kapanis",
 giris_long=PIV(5)+"RL: let p1 < p2 be the two most recent confirmed pivot highs; RL(x) = high[p1] + (high[p2]-high[p1])*(x-p1)/(p2-p1) (any slope). Signal: close[t] > RL(t) and close[t-1] <= RL(t-1) and no bar k in p2+5..t-1 had close[k] > RL(k) (first close above this line).",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5},
 fable_ekleri=[ek("channel top / resistance line","line through the last two confirmed 5-bar pivot highs","standard mechanical resistance line; covers both a channel's upper line and a resistance line"),
  ek("'ilk kez'","first close above the line since it was formed (second pivot confirmed)","needed to reset the 'first' counter"),EDEF],
 kitap_ozeti="Sinyal: fiyatın ilk kez kanaldan çıkışı veya direnç çizgisini kırıp bunun üzerinde kapanması.")

add("13925",yon="short",giris_tipi="kapanis",
 giris_short="Mother bar m with 1 <= t-1-m <= 5: every bar i in m+1..t-1 is inside the mother bar (high[i] <= high[m] and low[i] >= low[m]); use the earliest m that satisfies this. Signal: close[t] < low[m].",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="yok",parametreler={"max_ic_bar":5},
 fable_ekleri=[ek("'ana mum'","mother bar of an inside-bar formation (1 to 5 following bars inside its range)","standard mother/inside bar definition"),
  ek("'aralık desteğinin altında kalabilirse'","bar CLOSE below the mother bar low","a close beyond the level is the standard confirmation of holding below"),EDEF],
 kitap_ozeti="Ana mum aşağı kırılır ve fiyat aralık desteğinin altında kalırsa daha büyük bir düşüşün başlangıcı olabilir (short).")

add("14146",yon="both",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+TLUP(5)+"Signal: t >= q2+5, low[t] <= TL_up(t) + 0.1*ATR14[t] and close[t] > TL_up(t).",
 giris_short=TLDOWN(5)+"Signal: t >= p2+5, high[t] >= TL_down(t) - 0.1*ATR14[t] and close[t] < TL_down(t).",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tol_atr":0.1},
 fable_ekleri=[ETL(5),ek("'trend çizgisine tekrar ulaştığında'","bar touches the line within 0.1*ATR14 and closes on the trend side","touch-and-hold is the standard third-touch entry"),
  ek("direction","long at rising support line, short at falling resistance line","book: 'iki direnç veya destek noktası'"),EDEF],
 kitap_ozeti="İki direnç veya destek noktasıyla trend çizgisi çizilir; fiyat çizgiye tekrar ulaştığında işleme girilir.")

add("9590",yon="both",giris_tipi="kapanis",
 giris_long=PIV(5)+"Downtrend: EMA20[t] < EMA50[t]. R = high of the most recent confirmed pivot high. Signal: downtrend and close[t] > R and close[t-1] <= R.",
 giris_short="Uptrend: EMA20[t] > EMA50[t]. S = low of the most recent confirmed pivot low. Signal: uptrend and close[t] < S and close[t-1] >= S.",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"ema_hizli":20,"ema_yavas":50},
 fable_ekleri=[ek("trend","EMA20 vs EMA50","common short-term trend definition"),EPIV(5,"'önemli destek/direnç'"),
  ek("trade direction","in the direction of the violation (short on support break in uptrend, long on resistance break in downtrend)","book describes the violation as the signal without naming the side; trading the break is the standard reading"),EDEF],
 kitap_ozeti="Yükseliş trendinde önemli desteğin altına, düşüş trendinde önemli direncin üstüne geçilmesi (destek/direnç ihlali) beklenir.")

add("10717",yon="long",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=ATR+PIV(5)+"R = high of the most recent confirmed pivot high. At every bar close t with close[t] <= R place (or refresh) a buy-stop for the next bar.",
 seviye_long="R + 0.1*ATR14[t]",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tampon_atr":0.1},
 fable_ekleri=[EPIV(5,"resistance line"),ek("'hemen üzerinde'","0.1*ATR14 above R","small volatility-scaled buffer"),
  ek("order lifetime","1 bar, renewed each bar while price is below R","keeps the resting buy-stop current without look-ahead"),EDEF],
 kitap_ozeti="Kopuşu yakalamak için direnç çizgisinin hemen üzerine alım-stop emri konur.")

add("1461",yon="short",giris_tipi="kapanis",
 giris_short=ATR+"Strong down bar i: close[i] < open[i] and (open[i]-close[i]) >= 1.0*ATR14[i-1]. Signal: bars t-1 and t are both strong down bars.",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="yok",parametreler={"govde_atr":1.0,"ardisik":2},
 fable_ekleri=[ek("'güçlü düşüş günü'","bearish body >= 1*ATR14 of the previous bar","volatility-scaled definition of a strong bar, works on all symbols/timeframes"),EDEF],
 kitap_ozeti="İki ardışık güçlü düşüş günü görülürse piyasa satılır.")

add("14931",yon="both",giris_tipi="kapanis",
 giris_long=PIV(5)+"R = high of the most recent confirmed pivot high. Signal: close[t] > R and close[t-1] <= R.",
 giris_short="S = low of the most recent confirmed pivot low. Signal: close[t] < S and close[t-1] >= S.",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"pivot_N":5},
 fable_ekleri=[EPIV(5,"support/resistance"),ek("breakout confirmation","bar close beyond the level","owner's criterion: no order type -> signal at bar close"),EDEF],
 kitap_ozeti="Fiyat direncin üzerine çıkmaya başlayınca long, desteğin altına düşerse short girilir.")

add("15464",yon="long",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+"S = low of the most recent confirmed pivot low. Signal: low[t] <= S + 0.2*ATR14[t] and close[t] > S and close[t] > open[t].",
 stop="min(S, low[t]) - 0.1*ATR14[t]",hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tol_atr":0.2,"stop_tampon_atr":0.1},
 fable_ekleri=[EPIV(5,"support line"),ek("'sekme'","bar touches support within 0.2*ATR14 and closes above it as a bullish bar","standard bounce confirmation"),
  ek("stop distance below support","0.1*ATR14 below the lower of S and the bounce bar's low","book: stop below the support line; small buffer"),ETP],
 kitap_ozeti="Destek hattından sekmede alım yapılır, stop destek hattının altına konur.")

add("4458",yon="both",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+"Demand zone: confirmed pivot low at p (t-100 <= p) with max(high[p+1..p+5]) - low[p] >= 2.0*ATR14[p]; zone = [low[p], high[p]]. Use the most recent such zone that is fresh (no bar k in p+6..t-1 with low[k] <= high[p]). Signal: t >= p+6 and low[t] <= high[p] and close[t] >= low[p].",
 giris_short="Supply zone: confirmed pivot high at p (t-100 <= p) with high[p] - min(low[p+1..p+5]) >= 2.0*ATR14[p]; zone = [low[p], high[p]]; fresh = no bar k in p+6..t-1 with high[k] >= low[p]. Signal: t >= p+6 and high[t] >= low[p] and close[t] <= high[p].",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tepki_atr":2.0,"arama_bar":100},
 fable_ekleri=[ek("'güçlü piyasa dönüşü'","5-bar pivot followed within 5 bars by a move >= 2*ATR14 away","standard supply/demand strength test (strong departure)"),
  ek("zone","high-low range of the turning (pivot) bar; first return only, max age 100 bars","common zone drawing and freshness convention"),
  ek("direction","long at demand, short at supply","book's implied use of the returned zone"),EDEF],
 kitap_ozeti="Güçlü bir önceki piyasa dönüşü tespit edildikten sonra fiyatın o bölgeye dönmesi beklenir.")

CHAN=("Channel: let q1 < q2 be the two most recent confirmed pivot lows; LL(x) = low[q1] + (low[q2]-low[q1])*(x-q1)/(q2-q1); W = max(high[i] - LL(i) for i in q1..t); UL(x) = LL(x) + W. ")
add("13772",yon="long",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+CHAN+"Signal: t >= q2+5 and low[t] <= LL(t) + 0.2*ATR14[t] and close[t] >= LL(t).",
 stop="min(low[t], LL(t)) - 0.1*ATR14[t]",hedef="UL(x) evaluated at each bar x after entry with q1, q2, W frozen at the signal bar (exit when high[x] >= UL(x))",
 cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tol_atr":0.2,"stop_tampon_atr":0.1},
 fable_ekleri=[ek("channel construction","lower line through the last two confirmed 5-bar pivot lows; upper line parallel through the highest high since the first pivot","standard parallel-channel construction"),
  ek("'alt kısmından al'","bar touches lower line within 0.2*ATR14 and closes on/above it","minimal touch tolerance"),
  ek("'hemen altına' stop","0.1*ATR14 below the lower line / signal bar low","small buffer")],
 kitap_ozeti="Kanalın alt kısmından alınır, üst kısmında satılır; stop kanalın alt kısmının hemen altına konur.")

add("7977",yon="short",giris_tipi="kapanis",
 giris_short=ATR+"RH = max(high[t-20..t-1]), RL = min(low[t-20..t-1]). Signal: high[t] >= RH - 0.2*ATR14[t] and close[t] <= RH.",
 stop="max(RH, high[t]) + 0.1*ATR14[t]",hedef="RL + 0.2*ATR14[t]  (RL, ATR frozen at signal bar)",cikis="yok",
 filtre="ADX14[t] < 25 (Wilder ADX, lateral phase)",parametreler={"N":20,"tol_atr":0.2,"stop_tampon_atr":0.1,"adx":14,"adx_esik":25},
 fable_ekleri=[ek("channel/range edges","highest high / lowest low of the previous 20 bars","standard lateral range definition"),
  ek("'yanal aşama'","ADX(14) < 25","standard non-trending threshold"),
  ek("'üst kısmına doğru yükseldiğinde'","bar high within 0.2*ATR14 of RH, close not above RH","minimal touch tolerance"),
  ek("'hemen üzerine' stop","0.1*ATR14 above the upper edge","small buffer")],
 kitap_ozeti="Yanal aşamada fiyat kanalın üst kısmına yükselince short açılır, alt kısma düşünce kapatılır; stop üst kenarın hemen üzerine.")

add("10912",yon="short",giris_tipi="kapanis",
 giris_short=ATR+PIV(5)+TLDOWN(5)+"Touch: for j = t-1 or j = t: high[j] >= TL_down(j) - 0.2*ATR14[j] (j >= p2+5). Signal: touch and close[t] < low[t-1] and close[t] < TL_down(t).",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tol_atr":0.2},
 fable_ekleri=[ETL(5),ek("'trend çizgisine kadar yukarı hareket'","bar high within 0.2*ATR14 of the line","minimal touch tolerance"),
  ek("'tekrar aşağı hareket etmeye başladığında'","close below the previous bar's low","standard minimal reversal trigger"),EDEF],
 kitap_ozeti="Fiyatın aşağı eğimli trend çizgisine kadar yükselmesi beklenir; tekrar aşağı dönmeye başlayınca (short) girilir.")

add("2321",yon="long",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+"Breakout bar i0 with t-10 <= i0 < t: close[i0] > R and close[i0-1] <= R, R = high of the most recent pivot high confirmed at i0. Signal: all close[i0..t] > R, low[t] <= R + 0.2*ATR14[t], and no bar in i0+1..t-1 had low <= R + 0.2*ATR14 of that bar (first pullback to the level).",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"tol_atr":0.2,"pencere":10},
 fable_ekleri=[EPIV(5,"'önemli direnç'"),ek("pullback tolerance / window","0.2*ATR14 above R, within 10 bars of the breakout","usual retest band and window"),EDEF],
 kitap_ozeti="Önemli bir direnç aşıldıktan sonra, fiyat hâlâ üzerindeyken yapılan düzeltmede (geri çekilmede) alınır.")

add("15645",yon="short",giris_tipi="kapanis",
 giris_short=ATR+"Base: for a breakdown bar i0 with t-20 <= i0 < t: BH = max(high[i0-20..i0-1]), BL = min(low[i0-20..i0-1]), (BH-BL) <= 3.0*ATR14[i0-1], close[i0] < BL (use the most recent such i0). Signal: high[t] >= BL - 0.25*ATR14[t] and close[t] < BL and no bar in i0+1..t-1 had high >= BL - 0.25*ATR14 of that bar (first rally back) and no close[i0+1..t] > BH.",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="yok",parametreler={"N":20,"bant_atr":3.0,"tol_atr":0.25,"pencere":20},
 fable_ekleri=[ek("'taban'","20-bar consolidation with span <= 3*ATR14 that was broken to the downside by a close","standard base/box definition (same as congestion convention)"),
  ek("'tabana geri dönen ralli'","first bar whose high comes within 0.25*ATR14 of the base low within 20 bars, closing below it","standard retest-from-below definition"),
  ek("protective stop","1.5*ATR14","owner's default: book names a protective stop without a value"),ETP],
 kitap_ozeti="Tabana geri dönen rallide short açılır; koruyucu stop kullanılır.")

add("3763",yon="short",giris_tipi="kapanis",
 giris_short=PIV(3)+TLUP(3)+"Signal: t >= q2+3 and close[t] < TL_up(t) and close[t-1] >= TL_up(t-1).",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="close[t] < SMA200[t] (the rally is a pullback inside a downtrend)",parametreler={"pivot_N":3,"sma":200},
 fable_ekleri=[ek("rally's up trend line","line through the last two confirmed, rising 3-bar pivot lows","short-term swing convention for a pullback rally"),
  ek("'geri çekilme rallisi' context","close < SMA200","a pullback rally exists only inside a downtrend; SMA200 is the standard trend filter"),
  ek("instrument","short the perpetual instead of buying a put","options not available; same directional view"),EDEF],
 kitap_ozeti="Geri çekilme rallisinin yükselen trend çizgisi aşağı kırıldığı anda (put alımı ile) düşüş yönünde pozisyon alınır.")

add("5365",yon="long",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=TICK+"Signal bar t: close[t] > SMA50[t] and low[t] < low[t-1] and low[t-1] < low[t-2].",
 seviye_long="high[t] + 1 tick",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"sma":50,"geri_cekilme_bar":2},
 fable_ekleri=[ek("'yükseliş trendi'","close > SMA50","common intermediate trend definition"),
  ek("'en az iki günlük geri çekilme, daha düşük dipler'","two consecutive bars each with a lower low","literal reading of the quote"),
  ETICK,ek("order lifetime","1 bar (re-issued at the next bar's high if the pullback continues)","'önceki çubuğun yükseği' always refers to the latest bar"),
  ek("instrument","long the perpetual instead of buying options","options not available"),EDEF],
 kitap_ozeti="Yükseliş trendindeki bir hissede, en az iki günlük daha düşük dipli geri çekilmenin ardından önceki çubuğun yükseği kırılınca alınır.")

add("7465",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=TICK+"Bull micro channel: bars s..t-1 with low[i] >= low[i-1] for every i in s+1..t-1, length (t-s) >= 4, s chosen as early as possible. Range: ADX14[s] < 25; RH = max(high[s-20..s-1]). Strong breakout: there is b in s+1..t-1 with close[b-1] > RH and close[b] > RH. Pullback bar t: low[t] < low[t-1] (first bar that ends the micro channel). Signal = all of the above at bar t.",
 giris_short="Bear micro channel: bars s..t-1 with high[i] <= high[i-1] for every i in s+1..t-1, length >= 4; ADX14[s] < 25; RL = min(low[s-20..s-1]); strong breakout: b in s+1..t-1 with close[b-1] < RL and close[b] < RL; pullback bar t: high[t] > high[t-1].",
 seviye_long="high[t] + 1 tick",seviye_short="low[t] - 1 tick",
 stop=SL_B,hedef=TP_B,cikis="yok",filtre="yok",parametreler={"mikrokanal_min_bar":4,"range_N":20,"adx":14,"adx_esik":25},
 fable_ekleri=[ek("micro channel","consecutive bars whose low is not below the prior bar's low (mirror for bear)","Brooks' micro channel definition"),
  ek("trading range","ADX(14) < 25 at channel start; boundaries = high/low of the 20 bars before the channel","standard range definition"),
  ek("'kırılma güçlü mü'","two consecutive closes beyond the range boundary (breakout bar + follow-through)","standard follow-through test"),
  ek("pullback entry","stop order 1 tick beyond the first pullback bar, valid 1 bar","Brooks' first-pullback (H1/L1) entry"),EDEF],
 kitap_ozeti="Ticaret aralığında bir bacak 4+ barlık güçlü mikrokanalsa kırılmaya girilmez; kırılma güçlüyse kırılmadan sonraki geri çekilmede girilir.")

add("PA-KIR-02",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=ATR+TICK+PIV(5)+"Breakout bar i0: close[i0] > R and close[i0-1] <= R, R = high of the most recent pivot high confirmed at i0. Retest bar t with i0 < t <= i0+10: low[t] <= R + 0.2*ATR14[t] and close[t] >= R, all close[i0..t] >= R, and t is the first such bar after i0.",
 giris_short="Mirror: close[i0] < S and close[i0-1] >= S, S = low of the most recent pivot low confirmed at i0. Retest bar t with i0 < t <= i0+10: high[t] >= S - 0.2*ATR14[t] and close[t] <= S, all close[i0..t] <= S, first such bar.",
 seviye_long="high[t] + 1 tick",seviye_short="low[t] - 1 tick",
 stop="long: low[t] - 0.2*ATR14[t]; short: high[t] + 0.2*ATR14[t]",hedef=TP_B,cikis="yok",filtre="yok",
 parametreler={"pivot_N":5,"w_atr":0.2,"stop_tampon_atr":0.2,"pencere":10,"varyant":"b"},
 fable_ekleri=[ek("level R (PA-KIR-01 reference)","last confirmed 5-bar pivot high/low broken by a close","referenced item not supplied; standard breakout level"),
  ek("entry variant","(b) stop order beyond the retest bar","supported by most sources (PA, BR, MI, WO); catalog leaves the choice open"),
  ek("band w and stop buffer","0.2*ATR14 (PA source values)","single consistent source for both numbers"),
  ek("entry buffer / lifetime","1 tick, 1 bar","WO's tick buffer; standard next-bar confirmation"),
  ek("target","2R","PA-HDF-01/02/03 not supplied; owner default")],
 kitap_ozeti="Kırılım sonrası 10 bar içinde seviyeye dönüp seviye üstünde kapanan retest barı ile girilir; stop retest barı dibi − tampon.")

add("4806",yon="short",giris_tipi="limit",emir_gecerlilik_bar=5,
 giris_short="Classic floor pivots of the previous UTC day: P = (H+L+C)/3, R1 = 2*P - L. BOF bar t: high[t] > R1 and close[t] < R1 and close[t-1] <= R1; bars t and t-1 in the same UTC day as the pivot is valid for (on 1d: only bar t).",
 seviye_short="R1",
 stop=SL_S,hedef=TP_S,cikis="yok",filtre="yok",parametreler={"pivot":"classic floor","gecerlilik":5},
 fable_ekleri=[ek("BOF (breakout failure)","bar trades above R1 and closes back below it","standard failed-breakout definition"),
  ek("'3. mum'","not used as a condition","it describes the example chart, not a rule"),
  ek("retest order","sell limit at R1 valid 5 bars; cancelled at the UTC day change","'R1'in yeniden testinde' = price returns to R1; finite window needed"),EDEF],
 kitap_ozeti="R1'in üstünde kırılım başarısız olunca (BOF), R1'in yeniden testinde short açılır.")

add("2204",yon="long",giris_tipi="kapanis",
 giris_long="low[t] <= min(low[t-10..t-1])",
 stop=SL_L,hedef="max(high[t-10..t-1])  (frozen at signal bar; if it is <= entry use entry + 2*(entry-stop))",cikis="yok",filtre="yok",parametreler={"N":10},
 fable_ekleri=[ek("period (10 or 50)","10 bars","a 50-bar low is always also a 10-bar low, so N=10 covers both stated cases"),
  ek("'en düşük nokta'","LOW prices","book says lowest point"),
  ek("'direnç seviyesi tavanı'","highest high of the same 10 bars","ceiling of the same observed trend window"),
  ek("stop","1.5*ATR14","owner's default; no stop in book")],
 kitap_ozeti="Fiyat 10 veya 50 günlük trendin en düşük noktasına düştüğünde alınır, direnç tavanına ulaştığında satılır.")

add("11757",yon="long",giris_tipi="kapanis",
 giris_long=ATR+PIV(5)+"Rising channel: q1 < q2 the two most recent confirmed pivot lows with low[q2] > low[q1]; LL(x) = low[q1] + (low[q2]-low[q1])*(x-q1)/(q2-q1); W = max(high[i] - LL(i) for i in q1..t); MID(x) = LL(x) + W/2. Signal: t >= q2+5 and close[t] < MID(t) and close[t-1] >= MID(t-1) and close[t] > LL(t).",
 stop="entry - 1.0*ATR14[t]",hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5,"stop_atr":1.0},
 fable_ekleri=[ek("trend channel","rising line through the last two confirmed 5-bar pivot lows + parallel through the highest high since the first pivot","standard parallel-channel construction"),
  ek("'alt yarısına girerken'","close crosses from the upper half below the channel mid line while still above the lower line","literal mechanical reading"),
  ek("'8,0 puan' stop","1.0*ATR14","index points on a 1-minute chart are not transferable; 8 points is about one bar-ATR of that chart"),
  ek("target","2R, single exit","first target not quantified in book; partial close not modelled"),
  ek("timeframe","tested timeframes (15m-1d) instead of 1 minute","1m not in the test set")],
 kitap_ozeti="Trend kanalının alt yarısına girerken alınır; stop 8 puan aşağıda; ilk hedefte kısmi kâr alınır.")

add("5841",yon="both",giris_tipi="limit",emir_gecerlilik_bar=1,
 giris_long=ATR+PIV(5)+TLUP(5)+"ATRd = Wilder ATR(14) on UTC daily bars (last completed day). At every bar close t with t >= q2+5 and close[t] > TL_up(t), place (or refresh) a buy limit for the next bar.",
 giris_short=TLDOWN(5)+"At every bar close t with t >= p2+5 and close[t] < TL_down(t), place (or refresh) a sell limit for the next bar.",
 seviye_long="TL_up(t+1) + 0.1*ATR14[t]",seviye_short="TL_down(t+1) - 0.1*ATR14[t]",
 stop="long: TL_up(t+1) - 0.25*ATRd; short: TL_down(t+1) + 0.25*ATRd",hedef=TP_B,cikis="yok",filtre="yok",
 parametreler={"pivot_N":5,"giris_tampon_atr":0.1,"stop_atr_d":0.25},
 fable_ekleri=[ETL(5),ek("'birkaç pip' entry offset","0.1*ATR14 on the price side of the line","volatility-scaled equivalent of a few pips"),
  ek("'20-30 pip' stop distance","0.25*ATR14(daily) beyond the line (1 pip = daily ATR/100, 25 pip midpoint)","FX majors have ~100 pip daily ATR; converts pips to crypto"),
  ek("order type / lifetime","limit, 1 bar, refreshed each bar with the projected line value","book allows limit or market; limit catches the bounce at the line"),ETP],
 kitap_ozeti="Sıçramayı yakalamak için aşağı trend çizgisinin birkaç pip altına (short) veya yukarı trend çizgisinin üstüne (long) emir konur; stop seviyenin 20–30 pip ötesine.")

add("11153",yon="long",giris_tipi="kapanis",
 giris_long=PIV(5)+TLDOWN(5)+"Signal: t >= p2+5 and close[t] > TL_down(t) and close[t-1] <= TL_down(t-1).",
 stop=SL_L,hedef=TP_L,cikis="yok",filtre="yok",parametreler={"pivot_N":5},
 fable_ekleri=[ETL(5),ek("'üzerine geçerse'","bar close above the line","owner's criterion: signal at bar close"),EDEF],
 kitap_ozeti="Fiyat çizilen alçalan trend çizgisinin üzerine geçtiğinde alım yapılır.")

out=[]
for r in rows:
    s=S[r['kural_no']]
    o={"kural_no":r['kural_no'],"kod":"PA_"+r['kural_no'],"kitap":r['kitap_adi'],"sayfa":r['sayfa'],"stil":r['stil'],
       "kodlanabilir":True,"neden_kodlanamaz":"","yon":s['yon'],"giris_tipi":s['giris_tipi'],
       "emir_gecerlilik_bar":s.get('emir_gecerlilik_bar',0),
       "giris_long":s.get('giris_long',''),"giris_short":s.get('giris_short',''),
       "seviye_long":s.get('seviye_long',''),"seviye_short":s.get('seviye_short',''),
       "stop":s['stop'],"hedef":s['hedef'],"cikis":s['cikis'],"filtre":s['filtre'],
       "parametreler":s['parametreler'],"fable_ekleri":s['fable_ekleri'],"kitap_ozeti":s['kitap_ozeti']}
    out.append(o)
assert len(S)==len(rows)==len(out)
open(B+'spec/parti3.jsonl','w').write(''.join(json.dumps(o,ensure_ascii=False)+'\n' for o in out))
