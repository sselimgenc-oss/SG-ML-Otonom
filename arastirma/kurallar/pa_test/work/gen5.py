import json
B='/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/d1/'
rows=[json.loads(l) for l in open(B+'girdi/parti5.jsonl') if l.strip()]
def SW(n): return (f"Swing definition (fractal N={n}): bar p is a swing high SH if high[p] > max(high[p-{n}..p-1]) and high[p] > max(high[p+1..p+{n}]); swing low SL if low[p] < min(low[p-{n}..p-1]) and low[p] < min(low[p+1..p+{n}]); a swing is confirmed/usable only from bar p+{n} on. ")
ATR="ATR14 = Wilder ATR(14) on the tested timeframe. "
TICK="tick = Binance tickSize of the symbol. "
SL_="entry - 1.5*ATR14[t]"; SS_="entry + 1.5*ATR14[t]"
DSTOP_L=SL_; DSTOP_B="long: "+SL_+"; short: "+SS_
DT_L="entry + 2*(entry - stop)"; DT_B="long: entry + 2*(entry - stop); short: entry - 2*(stop - entry)"
def ek(k,d,g): return {"kriter":k,"deger":d,"gerekce":g}
def swek(n,why="standart fraktal pivot tanimi"): return ek("swing tepe/dip tanimi",f"{n}-bar fraktal, p+{n} barinda onayli",why)
TICKEK=ek("tampon ('hemen ustu/alti')","1 tick (Binance tickSize)","kitap tampon miktari vermiyor; en kucuk fiyat adimi standart")
S={}
def add(no,**k): S[no]=k

add("16057",yon="long",giris_tipi="kapanis",
 giris_long="Camarilla levels from previous UTC day (H,L,C): L3 = C - 1.1*(H-L)/4, L4 = C - 1.1*(H-L)/2, H3 = C + 1.1*(H-L)/4. Signal at bar t: (low[t] < L3 or close[t-1] < L3) and close[t] > L3 and close[t] > L4, where bars t and t-1 use the levels valid for bar t's UTC day. Levels are frozen at entry for stop/target.",
 stop="L4 - 1 tick (L4 of the entry day). "+TICK, hedef="H3 (of the entry day)", cikis="yok", filtre="yok", parametreler={"camarilla_mult":1.1},
 ekler=[ek("'altina inip tekrar ustune cikma' tanimi","low[t] < L3 veya close[t-1] < L3, ve close[t] > L3","L3 alti gorulup bar kapanisinin tekrar L3 ustunde olmasi; kapanis teyidi standart"),TICKEK,ek("hedef secimi","H3","kitabin ana hedefi H3; H4/H5 iz suren sistem gerektirdigi icin alinmadi")],
 ozet="Fiyat L3'un altina inip tekrar ustune cikinca al; stop L4 alti, hedef H3.")

add("12953",yon="long",giris_tipi="kapanis",giris_long="close[t] > max(close[t-19..t-1]) (close is the highest close of the last 20 bars including t)",
 stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="yok",parametreler={"N":20},ekler=[],ozet="Kapanis fiyati 20 gunluk en yuksek seviyedeyken satin al.")

add("3087",yon="both",giris_tipi="kapanis",
 giris_long="d[k] = close[k] - close[k-1]; sd = population standard deviation of d[t-99..t]; signal when d[t] > 2*sd and not (d[t-1] > 2*sd_prev) is NOT required: every bar with d[t] > 2*sd is a signal",
 giris_short="d[t] < -2*sd (same definitions)",stop=DSTOP_B,hedef=DT_B,cikis="opposite entry signal closes the open position (and opens the opposite one)",filtre="yok",parametreler={"N":100,"k":2},
 ekler=[ek("standart sapma penceresi","son 100 fiyat degisimi (t dahil), populasyon std","Kestner/TradeStation StdDev(close-close[1],100) kullanimi"),ek("ters sinyalde davranis","acik pozisyon kapanir, ters yone girilir","kitap simetrik long/short giris tanimliyor; tek yonlu pozisyon modunda zorunlu")],
 ozet="Bugunku fiyat degisimi son 100 gunluk degisimlerin std sapmasinin 2 katindan buyukse long, eksi 2 katindan kucukse short.")

add("9552",yon="both",giris_tipi="kapanis",giris_long="close[t] > close[t-1], evaluated only when not already long (flat or short)",giris_short="close[t] < close[t-1], evaluated only when not already short",
 stop="yok",hedef="yok",cikis="opposite signal (stop-and-reverse): long is closed and reversed when close[t] < close[t-1]; short when close[t] > close[t-1]; close[t] == close[t-1] keeps position",filtre="yok",parametreler={"N":1},
 ekler=[ek("cikis","ters sinyalde kapat ve ters yone gir; ATR stop/hedef yok","kitap kurali 'getiri pozitifken al, negatifken sat' seklinde surekli piyasada olan ters-sinyal sistemi tanimliyor"),ek("'sat' yorumu","short","kitap momentum stratejisinin long/short getirisini tartisiyor"),ek("ayni yonde tekrar sinyal","eklenmez (durum kosulu, olay degil)","her pozitif barda ekleme kitabin 1 birimlik kuralina aykiri")],
 ozet="Onceki 1 gunluk getiri pozitifse al, negatifse sat.")

add("PA-SDR-05",yon="both",giris_tipi="limit",emir=40,
 giris_long=SW(10)+"Up leg: the most recent confirmed swing is a swing high at bar b (B = high[b]); A = low of the last confirmed swing low before b; additionally B > high of the previous confirmed swing high (leg is a trend impulse). Setup becomes active at the confirmation bar t = b+10 and stays active while low > A and high <= B. On activation place three buy limits (1/3 size each) at the levels below close[t].",
 giris_short="Mirror: most recent confirmed swing is a swing low at bar b (B = low[b]); A = high of last confirmed swing high before b; B < low of previous confirmed swing low. Active while high < A and low >= B. Three sell limits (1/3 size each) at levels above close[t].",
 seviye_long="L_r = B - r*(B-A) for r in {0.382, 0.5, 0.618}",seviye_short="L_r = B + r*(A-B) for r in {0.382, 0.5, 0.618}",
 stop="long: A - 1 tick; short: A + 1 tick (structure stop beyond A, common to all three fills). "+TICK,hedef="per fill: long entry + 2*(entry - stop); short entry - 2*(stop - entry)",
 cikis="yok; unfilled limits are cancelled when setup deactivates (price beyond A or beyond B) or after 40 bars",filtre="yok",parametreler={"swing_N":10,"r":[0.382,0.5,0.618],"pay":"1/3"},
 ekler=[ek("giris varyanti","AN limit merdiveni (0.382/0.5/0.618 esit pay)","katalogdaki iki varyanttan tam sayisal olan; onay mumu varyanti tanimsiz"),ek("trend/bacak sarti","B onceki swing tepesinden yuksek (short: dusuk)","'Rejim: trend' icin gereken asgari HH/LL kosulu"),ek("hedef","2R","katalog PA-HDF-04'e atif yapiyor, bu satirda tanim yok; sahibin varsayilani"),ek("emir omru","40 bar veya yapi bozulana kadar","4 x swing N; limit emir icin ust sinir gerekli"),TICKEK,ek("kesisme / altin cep 0.66 / WO itis kosulu","kullanilmadi","katalogda opsiyonel/alternatif; mekanik kural icin gerekmiyor")],
 ozet="Trend bacagi A-B'nin 0.382/0.5/0.618 geri cekilme seviyelerine esit payli limit merdiven; stop A'nin otesi.")

add("3081",yon="both",giris_tipi="kapanis",giris_long="close[t] > close[t-80], evaluated only when not already long (signal fires when flat or short)",giris_short="close[t] < close[t-80], evaluated only when not already short",
 stop=DSTOP_B,hedef=DT_B,cikis="opposite entry signal closes the open position (and opens the opposite one)",filtre="yok",parametreler={"N":80},
 ekler=[ek("ayni yonde tekrar sinyal","durum kosulu: zaten ayni yondeyken yeni giris/ekleme yok; stop/hedef sonrasi kosul hala gecerliyse sonraki bar kapanisinda yeniden girilir","Kestner/TradeStation semantigi: long iken 'buy' islem yapmaz"),ek("ters sinyalde davranis","pozisyon kapanir ve ters yone girilir","kitap simetrik long/short giris tanimliyor")],
 ozet="Bugunku kapanis 80 gun onceki kapanistan buyukse long, kucukse short.")

add("1123",yon="both",giris_tipi="stop",emir=94,
 giris_long="Session = UTC day (00:00). Opening range OR = bars of the current UTC day that open before 00:30 on 15m (2 bars); on 1h and 4h the first bar of the day; ORH = max(high), ORL = min(low) of those bars. After the last OR bar closes, place buy stop at ORH. Max one long entry per UTC day. Timeframe 1d: no signals.",
 giris_short="Same OR; sell stop at ORL. Max one short entry per UTC day.",seviye_long="ORH",seviye_short="ORL",
 stop="(ORH + ORL)/2 for both directions",hedef="yok",cikis="close position at the close of the last bar of the entry UTC day; unfilled orders cancelled at the same time",filtre="yok",parametreler={"or_dakika":30,"seans_basi":"00:00 UTC"},
 ekler=[ek("seans baslangici","00:00 UTC","kripto 7/24; sahibin UTC gun siniri"),ek("1h/4h icin acilis araligi","gunun ilk bari","30 dk bu periyotlarda olculemez; en yakin karsilik"),ek("emir omru","UTC gun sonuna kadar (15m 94, 1h 23, 4h 5 bar)","kitap seans sonunda kapatmayi soyluyor"),ek("gunde yon basina 1 giris","1","ORB emirleri gun basinda bir kez verilir")],
 ozet="Ilk 30 dakikalik araligin ust esigi asilinca long, alt esigi asilinca short; stop aralik ortasi, seans sonunda kapat.")

add("1601",yon="long",giris_tipi="kapanis",
 giris_long=ATR+"k = largest integer such that max(high[t-k..t-1]) - min(low[t-k..t-1]) <= 2*ATR14[t-1]; require 3 <= k <= 8. And close[t] > max(high[t-3..t-1]) and (close[t]-low[t])/(high[t]-low[t]) >= 0.75.",
 stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="close[t] > SMA200[t] (uptrend)",parametreler={"k_min":3,"k_max":8,"bant_atr":2,"kapanis_ust":0.75,"sma":200},
 ekler=[ek("yatay konsolidasyon olcutu","3-8 barlik bant genisligi <= 2 x ATR14","kitap yalnizca 'yatay bant' diyor; ATR'ye gore dar aralik standart"),ek("'araligin ust kismi'","kapanis barin ust %25'inde","yaygin mum konum esigi"),ek("saglam yukselis trendi","close > SMA200","format belgesindeki standart trend tanimi")],
 ozet="Yukselis trendinde 3-8 seanslik yatay konsolidasyondan sonra son 3 gunun en yukseklerinin uzerinde ve aralığın ust kisminda kapanan mum.")

add("15179",yon="long",giris_tipi="stop",emir=20,
 giris_long=SW(3)+"Take the last four confirmed alternating swings P1 (SL), P2 (SH), P3 (SL), RH (SH) in time order. Conditions: low[P1] = min(low[P1-20..P1]) (1-2-3 low at a 20-bar bottom), low[P3] > low[P1], high[RH] > high[P2] (Ross Hook above point 2). At the bar t where RH is confirmed, if min(low[RH+1..t]) > low[P3], place buy stop. Order cancelled if low < low[P3] or after 20 bars.",
 seviye_long="high[RH] + 1 tick. "+TICK,stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="yok",parametreler={"swing_N":3,"dip_lookback":20},
 ekler=[swek(3,"1-2-3 ve Ross Hook pivotlari icin kisa vadeli fraktal"),ek("1 noktasi","20 barin en dusugu","1-2-3 dip tanimi geregi dusus sonu dibi olmali"),ek("giris tetikleyici","kanca tepesinin 1 tick ustune buy stop","Joe Ross'un standart Ross Hook girisi"),ek("emir omru","20 bar veya 3 noktasi kirilana kadar","yapi gecerliligi")],
 ozet="1-2-3 dibin 2 noktasini asan Ross Hook'tan baslayan duzeltme, trend yonunde yeni long firsati verir.")

add("2375",yon="both",giris_tipi="stop",emir=3,
 giris_long="Bar t is an inside bar: high[t] < high[t-1] and low[t] > low[t-1]; mother bar M = t-1. Place buy stop and sell stop (OCO: fill of one cancels the other). Orders cancelled after 3 bars.",giris_short="same setup",
 seviye_long="high[t-1] + 1 tick",seviye_short="low[t-1] - 1 tick. "+TICK,stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"emir_bar":3},
 ekler=[ek("ana cubuk tanimi","sonraki mumu tamamen icine alan mum (inside bar anasi)","standart mother bar / inside bar tanimi"),TICKEK,ek("emir omru ve OCO","3 bar, biri dolunca digeri iptal","inside bar kirilimi icin yaygin uygulama")],
 ozet="Ana cubugun en ustune ve en altina alim/satim stop emirleri konur, fiyat asinca dolar.")

add("15571",yon="long",giris_tipi="kapanis",
 giris_long=SW(2)+"SL1 = a confirmed swing low with low[SL1] = min(low[SL1-20..SL1]). SL2 = the first confirmed swing low after SL1 with low[SL2] > low[SL1] and min(low[SL1+1..t]) > low[SL1]. Signal at the bar t where SL2 is confirmed (t = SL2+2). Only the first higher low after each SL1 gives a signal.",
 stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="yok",parametreler={"swing_N":2,"dip_lookback":20},
 ekler=[swek(2,"gun ici kisa vadeli pivot"),ek("'ilk' icin referans","20 barin en dusugu olan swing dipten sonraki ilk yukselen dip","referans dip gerekli; tum periyotlarda calisan tanim"),ek("zaman dilimi","test edilen periyot","5 dk test periyotlarinda yok")],
 ozet="Agresif trader, 5 dakikalik grafikte olusan ilk yukselen dipten satin alir.")

add("3169",yon="long",giris_tipi="kapanis",
 giris_long="iH = index of the highest close in close[t-39..t] (latest if tie), iL = index of the lowest close in close[t-39..t] (latest if tie). cond[t] = (iH > iL). Signal when cond[t] is true and cond[t-1] is false.",
 stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="yok",parametreler={"N":40},
 ekler=[ek("giris tetikleyici","kosulun yanlistan dogruya gectigi bar","kitap satiri yon filtresi; 40 gunluk zirve kirilimi ile birlestirilirse filtre her zaman dogru olur, bu yuzden kosulun kendisi tetikleyici yapildi"),ek("zirve/dip olcumu","kapanis","sahibin N-gun kriteri")],
 ozet="Yalnizca 40 gunun en yuksegi 40 gunun en dusugunden daha yakin zamanda olusmussa long girilir.")

add("15868",yon="both",giris_tipi="stop",emir=1,
 giris_long="Round-number step S per symbol: BTC 1000, ETH 100, SOL 10, BNB 10, XRP 0.1, TRX 0.01. pip = S/100. At every bar close (when flat) place buy stop for the next bar at the next round number above close plus 1 pip.",giris_short="At every bar close (when flat) place sell stop at the next round number below close minus 1 pip.",
 seviye_long="(floor(close[t]/S) + 1)*S + S/100",seviye_short="(ceil(close[t]/S) - 1)*S - S/100",
 stop="initial: long entry - 0.5*S, short entry + 0.5*S (50 pips); trailing: long stop = max(previous stop, highest high since entry - 0.5*S); short stop = min(previous stop, lowest low since entry + 0.5*S), updated at each bar close",
 hedef="yok",cikis="yok",filtre="yok",parametreler={"S":{"BTC":1000,"ETH":100,"SOL":10,"BNB":10,"XRP":0.1,"TRX":0.01},"stop_pip":50,"tampon_pip":1},
 ekler=[ek("yuvarlak sayi adimi","BTC 1000, ETH 100, SOL 10, BNB 10, XRP 0.1, TRX 0.01; pip = adim/100","forex ornegindeki 100 piplik (00) seviyelerin kripto karsiligi"),ek("iz suren stop mesafesi","50 pip (baslangic stopu ile ayni)","kitap iz suren stop diyor ama mesafe vermiyor"),ek("hedef","yok","kitap yalnizca iz suren stop veriyor")],
 ozet="Yuvarlak sayilarin 1 pip otesinde kirilima gir, 50 pip stop koy ve stopu iz surdur.")

TLD="Down trendline: SH1, SH2 = the last two confirmed swing highs (SH2 newer) with high[SH2] < high[SH1]; TL[k] = high[SH2] + (high[SH2]-high[SH1])/(SH2-SH1)*(k-SH2). "
TLU="Up trendline: SL1, SL2 = the last two confirmed swing lows (SL2 newer) with low[SL2] > low[SL1]; TL[k] = low[SL2] + (low[SL2]-low[SL1])/(SL2-SL1)*(k-SL2). "
add("3764",yon="long",giris_tipi="kapanis",giris_long=SW(5)+TLD+"Signal: close[t] > TL[t] and close[t-1] <= TL[t-1].",
 stop="TL[t] - 0.2*ATR14[t] (fixed at entry)",hedef="TL[t]*1.17",cikis="yok",filtre="close[t] > SMA200[t] (bull market)",parametreler={"swing_N":5,"hedef_pct":17,"stop_tampon_atr":0.2,"sma":200},
 ekler=[swek(5),ek("dusus trend cizgisi","son 2 onayli swing tepeden (alcalan)","kitap cizim algoritmasi vermiyor; standart iki nokta cizgisi"),ek("kirilim","cizgi ustu kapanis","standart kapanis teyidi"),ek("stop tamponu","0.2 x ATR14","'hemen altina' icin mesafe gerekli"),ek("hedef","%17 (kitaptaki %17-20 araliginin alt ucu)","ilk ulasilan seviye"),ek("boga piyasasi","close > SMA200","standart trend tanimi")],
 ozet="Boga piyasasi duzeltmesindeki dusus trend cizgisinin yukari kirilimi alim sinyalidir; stop cizginin hemen alti, kirilimdan %17-20 yukarida kar al.")

add("16181",yon="both",giris_tipi="kapanis",giris_long="close[t] > max(close[t-20..t-1]) and (high[t]-close[t]) <= 0.25*(high[t]-low[t])",giris_short="close[t] < min(close[t-20..t-1]) and (close[t]-low[t]) <= 0.25*(high[t]-low[t])",
 stop=DSTOP_B,hedef="yok",cikis="exit at the close of bar t+1 (next bar after entry)",filtre="yok",parametreler={"N":20,"kapanis_pct":0.25},
 ekler=[ek("kopma tanimi","20 barlik en yuksek/dusuk kapanisin asilmasi","kitap aralik/trend cizgisi/bosluk diyor; mekanik karsiligi N-bar aralik kirilimi, N=20 standart")],
 ozet="Kopma gununun sonunda, kapanis gunun en yukseginin %25'i icindeyse al (kisa icin en dusugun %25'i); ertesi gun cik.")

add("12068",yon="short",giris_tipi="kapanis",giris_short=ATR+SW(2)+"Consolidation: max(high[t-5..t-1]) - min(low[t-5..t-1]) <= 2*ATR14[t-1]. Signal: close[t] < min(low[t-5..t-1]) and close[t-1] >= min(low[t-6..t-2]) is not required; only the first bar closing below the range counts (close[t-1] >= min(low[t-5..t-1])).",
 stop="high of the most recent confirmed swing high (N=2) that is above entry; if none within the last 20 bars, max(high[t-5..t])",hedef="entry - 2*(stop - entry)",cikis="yok",filtre="yok",parametreler={"N":5,"bant_atr":2,"swing_N":2},
 ekler=[ek("'birkac mum'","5 bar","kitap sayi vermiyor"),ek("daralma olcutu","5 barlik toplam aralik <= 2 x ATR14","kitap yalnizca dar aralik gosteriyor"),swek(2,"'kucuk salinim' icin kisa fraktal"),ek("hedef","2R","kitap hedef vermiyor")],
 ozet="Ilk mum onceki birkac mumun daralma araliginin altina inerse sat; stop en son kucuk salinim tepesinde.")

add("12321",yon="both",giris_tipi="kapanis",giris_long="Box = bars of the current UTC day with open time in [00:00, 08:00) UTC; BH = max(high), BL = min(low). For bars with open time in [08:00, 17:00) UTC: close[t] > BH and no earlier bar of this window today closed outside the box (first close outside only). Timeframe 1d: no signals.",
 giris_short="Same box and window: close[t] < BL, first close outside the box today.",stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"kutu":"00:00-08:00 UTC","islem":"08:00-17:00 UTC"},
 ekler=[ek("kutu saatleri","00:00-08:00 UTC (Asya seansi)","Londra kopusunun standart kutusu Londra acilisi oncesi Asya araligidir"),ek("islem penceresi","08:00-17:00 UTC, gunde ilk kutu disi kapanis","Londra seansi; kitap 'kapandigi anda' diyor")],
 ozet="Seansin en yuksek ve en dusugu kutuyu olusturur; mum kutunun disinda kapaninca o yone islem, yalnizca igne ise yok say.")

add("4595",yon="both",giris_tipi="kapanis",giris_long=SW(5)+"R = high of the most recent confirmed swing high. Signal: close[t] > R and close[t-1] <= R.",giris_short="S = low of the most recent confirmed swing low. Signal: close[t] < S and close[t-1] >= S.",
 stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="long: close[t] > SMA200[t]; short: close[t] < SMA200[t] (trending market, trade with trend)",parametreler={"swing_N":5,"sma":200},
 ekler=[swek(5,"destek/direnc = son onayli swing dip/tepe"),ek("'basarili asma'","seviyenin otesinde bar kapanisi","standart kirilim teyidi"),ek("trend","close SMA200 ustu/alti","standart trend tanimi")],
 ozet="Trendli piyasada fiyat destek/direnci basariyla asarsa bu seviyeler giris seviyeleri olarak kullanilir.")

add("12906",yon="both",giris_tipi="stop",emir=96,giris_long="At the first bar of each UTC day: O = open of the UTC day (00:00), dATR = Wilder ATR(14) on UTC daily bars up to the previous day. Place buy stop valid until the end of that UTC day. Max one long entry per day. (1d timeframe: order valid for that single bar.)",giris_short="Sell stop, same rules.",
 seviye_long="O + 0.5*dATR",seviye_short="O - 0.5*dATR",stop=DSTOP_B.replace("[t]","[bar before fill]"),hedef=DT_B,cikis="yok",filtre="yok",parametreler={"ofset_atr":0.5},
 ekler=[ek("ofset","0.5 x gunluk ATR14","kitap ofset degeri vermiyor; volatilite kirilimi sistemlerinde yaygin kat sayi"),ek("acilis","00:00 UTC gunluk acilis","sahibin UTC gun siniri"),ek("emir omru","UTC gun sonu","acilis bazli emirler gunluk yenilenir")],
 ozet="Acilis fiyatindan bir ofset hesaplanir; acilisin ustune buy stop, altina sell stop verilir.")

add("5098",yon="both",giris_tipi="kapanis",giris_long="Initial balance IB = bars of the current UTC day opening in [00:00, 01:00) UTC (15m: 4 bars; 1h: 1 bar; 4h: first bar of the day); IBH = max(high), IBL = min(low). For later bars of the same UTC day: close[t] > IBH and it is the first close outside [IBL, IBH] today. Timeframe 1d: no signals.",
 giris_short="close[t] < IBL and it is the first close outside [IBL, IBH] today.",stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"ib_dakika":60},
 ekler=[ek("seans basi ve IB suresi","00:00 UTC, ilk 60 dk","Market Profile'da baslangic dengesi seansin ilk saatidir"),ek("kirilim","IB disinda ilk bar kapanisi","standart kapanis teyidi"),ek("'yeni degere egilim'","kullanilmadi","olculebilir tanimi yok"),ek("yon","her iki yon","kitap yon belirtmiyor, aralik kirilimi iki yonludur")],
 ozet="Fiyat baslangic dengesi araligini kirip yeni degere dogru egilim gosterdiginde.")

add("16720",yon="long",giris_tipi="stop",emir=1,giris_long=SW(5)+"PH = high of the most recent confirmed swing high, PL = low of the most recent confirmed swing low. At each bar close while flat, if close[t] <= PH and PL < close[t], place buy stop for the next bar.",
 seviye_long="PH + 1 tick. "+TICK,stop="initial: PL - 1 tick; trailing: whenever a new swing low is confirmed after entry, stop = max(previous stop, that low - 1 tick)",hedef="yok",cikis="yok",filtre="yok",parametreler={"swing_N":5},
 ekler=[swek(5),TICKEK,ek("hedef","yok; stop yeni swing diplerin altina tasinir","kitabin 'takip etmeye devam et' secenegi; 'sonraki salinim yuksegi' onceden bilinemez")],
 ozet="Onceki zirvenin kirilmasiyla alim tetiklenir; stop salinim dibinin altinda, sonraki salinim yukseginde cik veya takip et.")

add("6578",yon="long",giris_tipi="kapanis",giris_long="r = close[t]/close[t-1] - 1; 0.03 <= r <= 0.05 and close[t] > max(close[t-10..t-1])",stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="yok",parametreler={"N":10,"r_min":0.03,"r_max":0.05},
 ekler=[ek("N secimi","10","'10 veya 20' kosulu mantiksal olarak 10 barlik zirveye esittir (20 barlik zirve ayni zamanda 10 barlik zirvedir)"),ek("%3-5 olcumu","bar kapanisinin onceki kapanisa gore degisimi","kirilim barinin buyuklugu icin standart olcu")],
 ozet="10 veya 20 gunun en yuksek seviyesine ulasan %3-5'lik bir kirilim.")

add("7042",yon="both",giris_tipi="kapanis",giris_long="close[t] > max(close[t-200..t-1])",giris_short="close[t] < min(close[t-200..t-1])",stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"N":200},
 ekler=[ek("'uzun vadeli' bakis periyodu","200 bar","uzun vade icin en yaygin teknik analiz periyodu (SMA200 ile ayni)")],
 ozet="Fiyat uzun vadeli zirveyi asarsa yukselisin, uzun vadeli dibin altina duserse dususun devami beklenir.")

PIV="Classic floor pivots from previous UTC day (H,L,C): P=(H+L+C)/3, R1=2P-L, S1=2P-H, R2=P+(H-L), S2=P-(H-L), R3=H+2*(P-L), S3=L-2*(H-P). "
add("7339",yon="both",giris_tipi="stop",emir=96,giris_long=PIV+"PC = previous UTC day close, O = open of current UTC day, D = 0.5 * Wilder ATR(14) of UTC daily bars up to the previous day. At the first bar of the UTC day, if O > P place buy stop valid until end of the UTC day. Max one entry per day.",giris_short="If O < P place sell stop valid until end of the UTC day.",
 seviye_long="PC + D",seviye_short="PC - D",stop=DSTOP_B.replace("[t]","[bar before fill]"),hedef="long: min(entry + D, lowest level of {P,R1,R2,R3} that is > entry); short: max(entry - D, highest level of {P,S1,S2,S3} that is < entry)",cikis="yok",filtre="included in entry (open vs pivot)",parametreler={"D_atr":0.5},
 ekler=[ek("200 pip karsiligi","0.5 x gunluk ATR14","altin pip mesafesi kriptoya tasinamaz; pivot araliklariyla karsilastirilabilir volatilite olcusu"),ek("pivot-acilis filtresi","acilis > pivot ise yalniz long, acilis < pivot ise yalniz short","kitap iliskinin yonunu yazmiyor; floor pivot'un standart yorumu"),ek("emir omru","UTC gun sonu","gunluk seviyeler")],
 ozet="Pivotu ciz, pivot-acilis iliskisine bak; onceki gun kapanisinin 200 pip ustune buy stop, altina sell stop; hedef sonraki 200 pip veya sonraki pivot (hangisi yakinsa).")

add("7405",yon="long",giris_tipi="kapanis",giris_long="close[t] > max(high[0..t-1]) (all-time high of the available history) and t >= 200",stop=DSTOP_L,hedef=DT_L,cikis="time exit: close position at the close of bar t+3 if still open",filtre="yok",parametreler={"tutma_bar":3,"min_gecmis":200},
 ekler=[ek("'mavi gokyuzu'","mevcut verinin tum zamanlar zirvesi, en az 200 bar gecmis","blue sky = ustte direnc olmayan tarihi zirve"),ek("'birkac gun'","3 bar","birkac = 3 yaygin yorum")],
 ozet="Mavi gokyuzu kirilimina girersen yakindan izle ve birkac gunden uzun tutma.")

add("8564",yon="both",giris_tipi="stop",emir=92,giris_long="Range = bars of the current UTC day opening in [00:00, 01:00) UTC (15m: 4 bars; 1h and 4h: first bar); RH = max(high) (resistance), RL = min(low) (support). After the range closes place buy stop and sell stop valid until end of the UTC day; OCO (fill of one cancels the other). Timeframe 1d: no signals.",giris_short="same setup",
 seviye_long="RH",seviye_short="RL",stop="long: RL; short: RH",hedef="long: entry + 2*(entry - stop); short: entry - 2*(stop - entry)",cikis="yok",filtre="yok",parametreler={"aralik_dakika":60},
 ekler=[ek("islem araligi tanimi","UTC gununun ilk 60 dakikasinin en yuksek/dusugu","kitap satiri araligin nasil belirlendigini vermiyor; seans basi araligi standart"),ek("zaman dilimi","test edilen periyot","M5 test periyotlarinda yok"),ek("emir omru / OCO","UTC gun sonu, biri dolunca digeri iptal","stop karsi seviyede oldugu icin iki emir ayni anda acik kalamaz")],
 ozet="Islem araligi belirlenince direncte bekleyen long (stop destekte), destekte bekleyen short (stop direncte); kar hedefi stopun 2 kati.")

add("14313",yon="both",giris_tipi="stop",emir=96,giris_long="H, L = previous UTC day high and low. At the first bar of each UTC day place buy stop and sell stop valid until end of that UTC day. Max one entry per direction per day.",giris_short="same setup",seviye_long="H",seviye_short="L",
 stop="long: entry - (H - L); short: entry + (H - L)",hedef="long: entry + (H - L); short: entry - (H - L)",cikis="yok",filtre="yok",parametreler={},
 ekler=[ek("Yuksek/Dusuk seviyeleri ve zaman","onceki UTC gununun yuksegi/dusugu, emirler gun basinda","kitap secimi kullaniciya birakiyor; en yaygin referans")],
 ozet="Iki seviye (Yuksek, Dusuk) ve bir zaman sec; Yuksek kirilirsa al, Dusuk kirilirsa sat; TP=SL=(H-L).")

add("10609",yon="both",giris_tipi="stop",emir=1,giris_long=ATR+SW(5)+"Resistance R: among confirmed swing highs with p in [t-100, t-5], take the most recent one a; if another one b exists with |high[a]-high[b]| <= 0.25*ATR14[t] (most recent such b), and no close[k] > max(high[a],high[b]) for k in [min(a,b), t], then R = max(high[a],high[b]). While R exists and position is flat, place buy stop for the next bar at each bar close.",
 giris_short="Support S: same with confirmed swing lows: |low[a]-low[b]| <= 0.25*ATR14[t], no close below min(low[a],low[b]) since; S = min(low[a],low[b]). Sell stop.",seviye_long="R + 1 tick",seviye_short="S - 1 tick. "+TICK,stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"swing_N":5,"lookback":100,"tolerans_atr":0.25},
 ekler=[swek(5),ek("'temel' destek/direnc","son 100 barda en az 2 swing'in 0.25 x ATR icinde ayni seviyede olmasi","temel seviye = birden cok kez test edilmis seviye"),TICKEK],
 ozet="Temel destek ve direnc seviyelerinin ustune/altina buy-stop veya sell-stop koymak kirilimi islemenin en dogrudan yoludur.")

add("PA-KIR-01",yon="both",giris_tipi="kapanis",giris_long="R = max(close[t-50..t-1]); close[t] > R",giris_short="Sup = min(close[t-50..t-1]); close[t] < Sup",
 stop="long: R - 1.0*ATR14[t]; short: Sup + 1.0*ATR14[t]",hedef=DT_B,cikis="yok",filtre="long: close[t] > SMA200[t]; short: close[t] < SMA200[t]",parametreler={"N":50,"stop_atr":1.0,"sma":200},
 ekler=[ek("varyant secimi","N-bar kapanis kirilimi (TE), N=50","katalogdaki tek tam sayisal varyant; N listesinin ilki"),ek("giris","sinyal bari kapanisinda piyasa","'sonraki bar acilisinda piyasa'nin motor karsiligi"),ek("hedef","2R","katalog PA-STP-02/PA-HDF-03'e atif yapiyor, bu satirda tanim yok"),ek("opsiyonel hacim/govde filtreleri","kullanilmadi","katalog 'hepsi opsiyonel' diyor"),ek("short filtresi","close < SMA200","katalog yon 'her ikisi'; long filtresinin simetrigi")],
 ozet="Kirilim kapanisla tanimlanir: N-bar kapanis zirvesi asilir (N 50/100/200), trend filtresi c > MA200; stop kirilan seviyenin 1 ATR otesi.")

add("11908",yon="long",giris_tipi="kapanis",giris_long="close[t] > max(close[t-250..t-1]) and volume[t] > 1.5*SMA(volume,20)[t-1]",stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="yok",parametreler={"N":250,"hacim_kat":1.5,"hacim_sma":20},
 ekler=[ek("yeni zirve periyodu","250 bar","'yeni zirve' taramalarinin standardi 52 hafta ~ 250 islem gunu"),ek("guclu hacim","hacim > 1.5 x 20 barlik ortalama hacim","yaygin hacim teyidi esigi")],
 ozet="Blue Sky Breakout: yeni fiyat zirveleri yapan ve bu zirvelerde guclu hacim birikimi gosteren hisseler, yalnizca long.")

add("2154",yon="long",giris_tipi="limit",emir=1,giris_long=ATR+SW(5)+"S = low of the most recent confirmed swing low, R = high of the most recent confirmed swing high. At each bar close while flat, if S < close[t] < R and no close below S since the swing low bar, place buy limit for the next bar.",
 seviye_long="S",stop="S - 0.5*ATR14[t]",hedef="R (value at order placement)",cikis="yok",filtre="yok",parametreler={"swing_N":5,"stop_tampon_atr":0.5},
 ekler=[swek(5,"destek/direnc = son onayli swing dip/tepe"),ek("'biraz alti' stop tamponu","0.5 x ATR14","mesafe gerekli; gurultu payi icin yaygin deger"),ek("'dirence yaklasinca'","direnc seviyesine dokunma","tolerans eklemeden en yalin karsilik")],
 ozet="Destek noktasindan gir, destegin biraz altina stop koy, fiyat dirence yaklasinca sat.")

add("3369",yon="long",giris_tipi="limit",emir=1,giris_long=ATR+SW(5)+"S = low of the most recent confirmed swing low, R = high of the most recent confirmed swing high. At each bar close while flat, if S < close[t] < R and no close below S since the swing low bar, place buy limit for the next bar.",
 seviye_long="S - 0.1*ATR14[t]",stop="entry - 1.5*ATR14[t]",hedef="R + 0.1*ATR14[t] (sell limit, value at order placement)",cikis="yok",filtre="yok",parametreler={"swing_N":5,"mesafe_atr":0.1},
 ekler=[swek(5,"destek/direnc = son onayli swing dip/tepe"),ek("'hemen alti/ustu' mesafesi","0.1 x ATR14","mesafe gerekli; kucuk volatilite payi")],
 ozet="Destegin hemen altina alim limit emri (sicrama yakalamak icin), direncin hemen ustune satis limit emri (kar almak icin).")

add("12923",yon="long",giris_tipi="limit",emir=96,giris_long=PIV+"At the first bar of each UTC day place a buy limit at S3, valid until the end of that UTC day. Max one entry per day.",seviye_long="S3",
 stop="entry - 1.5*ATR14[bar before fill]",hedef="S2 (of the entry day)",cikis="yok",filtre="yok",parametreler={},
 ekler=[ek("'sabahin gec saatleri'","kullanilmadi","kripto 7/24; saat kosulu kitapta senaryo anlatimi"),ek("emir omru","UTC gun sonu","gunluk pivotlar")],
 ozet="Piyasa S3'e dustugunde kisa vadeli long alinabilir; kar hedefi S2.")

add("7475",yon="long",giris_tipi="limit",emir=10,giris_long=SW(3)+"Use the alternating sequence of confirmed swings ending with a swing high: ..., L1, H1, L2, H2 (and optionally L0, H0 before). Stair step between consecutive pushes i-1 -> i holds if low[L_i] < low[L_(i-1)], high[H_i] < high[H_(i-1)] and high[H_i] > low[L_(i-1)] (overlap). k = number of completed pushes (swing lows) in the unbroken stair chain ending at the latest swing low. If k == 2 or k == 3, at the bar where the latest swing high is confirmed place buy limit (buys the 3rd / 4th push down as it tests the previous push low). Cancel after 10 bars or if a new swing is confirmed.",
 seviye_long="low of the latest confirmed swing low (previous push low)",stop="entry - 1.5*ATR14[bar before fill]",hedef=DT_L,cikis="yok",filtre="yok",parametreler={"swing_N":3,"emir_bar":10},
 ekler=[swek(3,"itme sayimi icin"),ek("ayi merdiveni tanimi","ardisik dusuk dipler + dusuk tepeler + her tepki onceki dibin ustune ortusur","merdiven kalibinin standart tanimi (ortusen, zayif dusus)"),ek("giris","onceki itmenin dibine alim limiti","kitap 'onceki itmenin dibini test' diyor"),ek("emir omru","10 bar","limit emir icin ust sinir")],
 ozet="Ayi merdiveni modelinde, onceki itmenin dibini test eden ucuncu veya dorduncu asagi itmeyi satin al.")

add("9803",yon="both",giris_tipi="kapanis",giris_long=ATR+"Selling climax bar s: volume[s] > 2*SMA(volume,20)[s-1] and close[s] < open[s]. No Supply bar t with s < t <= s+20: close[t] < close[t-1], (high[t]-low[t]) < ATR14[t-1], volume[t] < volume[t-1] and volume[t] < volume[t-2], and low[s] <= close[t] <= high[s] (same price level). Use the most recent s; no close below low[s] between s and t.",
 giris_short="Buying climax bar s: volume[s] > 2*SMA(volume,20)[s-1] and close[s] > open[s]. No Demand bar t with s < t <= s+20: close[t] > close[t-1], (high[t]-low[t]) < ATR14[t-1], volume[t] < volume[t-1] and volume[t] < volume[t-2], low[s] <= close[t] <= high[s]; no close above high[s] between s and t.",
 stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"klimaks_hacim_kat":2,"hacim_sma":20,"pencere":20},
 ekler=[ek("iklimsel hacim","hacim > 2 x 20 barlik ortalama","VSA'da ultra yuksek hacim esigi"),ek("No Demand / No Supply bari","dar aralikli (aralik < ATR14) yukari/asagi kapanan bar, hacmi onceki 2 bardan dusuk","Tom Williams/Gavin Holmes VSA tanimi"),ek("'ayni fiyat seviyesi'","kapanis klimaks barinin araliginda, en gec 20 bar sonra","tolerans gerekli"),ek("yon","satis klimaksi + No Supply = long; alis klimaksi + No Demand = short","VSA standart yorumu")],
 ozet="Alisilmadik yuksek hacimden (klimaks) sonra ayni fiyat seviyesinde dusuk hacim (Talep Yok / Arz Yok) bularak firsat belirle.")

add("PA-MUM-07",yon="both",giris_tipi="stop",emir=1,
 giris_long="p0..p3 = four consecutive bars t-3..t. e_k = low[p_(k-1)] - low[p_k] for k=1..3; all e_k > 0 and (e1 > e2 > e3 [bull deceleration] or e1 < e2 < e3 [anti-climax]). L = low[p3]. Setup bar: p3 if close[p3] > open[p3]; otherwise the first bar b in t+1..t+3 with close[b] > open[b], provided no bar after p3 up to b has high < L (invalidation). At the close of the setup bar place buy stop valid for the next 1 bar only.",
 giris_short="d_k = high[p_k] - high[p_(k-1)] for k=1..3; all d_k > 0 and (d1 > d2 > d3 [bear deceleration] or d1 < d2 < d3 [anti-climax]). L = high[p3]. Setup bar: p3 if close[p3] < open[p3]; otherwise the first bar b in t+1..t+3 with close[b] < open[b], provided no bar after p3 up to b has low > L. Sell stop valid for the next 1 bar only.",
 seviye_long="high[setup bar] + 1 tick",seviye_short="low[setup bar] - 1 tick. "+TICK,stop="long: low[setup bar] - 1 tick; short: high[setup bar] + 1 tick",hedef=DT_B,cikis="yok",filtre="yok",parametreler={"bekleme_bar":3},
 ekler=[ek("p0..p3","ardisik 4 bar","katalog basligi '4 bar' ve 'ardisik p0..p3' diyor"),ek("'ilk uygun bar'","p3'ten sonraki en fazla 3 bar icinde kurulum yonunde kapanan (close>open / close<open) ilk bar","bekleme siniri gerekli"),ek("long icin gecersizlik","bar high < L","katalogdaki short kuralinin (bar l > L) simetrigi"),TICKEK],
 ozet="Ardisik 4 barda uc farklari azalan (yavaslama) veya artan (doruk karsiti) yapi; kurulum barinin ters ucuna stop emri, yalniz izleyen 1 barda; stop kurulum bari ucu, hedef 2R.")

add("2433",yon="both",giris_tipi="kapanis",giris_long="EMA20, EMA50 on close. low[t] <= EMA20[t] and low[t-1] > EMA20[t-1] and close[t] > EMA50[t] and EMA20[t] > EMA50[t]",
 giris_short="high[t] >= EMA20[t] and high[t-1] < EMA20[t-1] and close[t] < EMA50[t] and EMA20[t] < EMA50[t]",
 stop="long: min(low[t-4..t]) - 1 tick; short: max(high[t-4..t]) + 1 tick. "+TICK,hedef=DT_B,cikis="yok",filtre="included in entry (EMA20 vs EMA50 trend)",parametreler={"ema_hizli":20,"ema_yavas":50,"dip_lookback":5},
 ekler=[ek("hareketli ortalama","EMA20","swing geri cekilmeleri icin en yaygin ortalama"),ek("trend yonu","EMA20 > EMA50 ve close > EMA50 (short tersi)","kitap adimlari trend yonunde islem ongoruyor; standart tanim"),ek("'en son dusuk/yuksek'","son 5 barin en dusugu/yuksegi, 1 tick otesi","geri cekilme dibi"),ek("hedef","2R","kitap 'kar hedefiniz' diyor, deger yok"),ek("'destek seviyesi' secenegi ve 'tersine donerse cik'","kullanilmadi","hareketli ortalama dali secildi; ters donus olculebilir degil")],
 ozet="Piyasa hareketli ortalamaya veya destege geri donunce gir; stop en son dibin altina (short icin tepenin ustune); hedefe ulasinca cik.")

def tl(no,ozet):
    add(no,yon="both",giris_tipi="kapanis",giris_long=ATR+SW(5)+TLU+"Signal: low[t] <= TL[t] + 0.2*ATR14[t] and close[t] > TL[t] and low[t-1] > TL[t-1] + 0.2*ATR14[t-1].",
     giris_short=TLD+"Signal: high[t] >= TL[t] - 0.2*ATR14[t] and close[t] < TL[t] and high[t-1] < TL[t-1] - 0.2*ATR14[t-1].",stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"swing_N":5,"tolerans_atr":0.2},
     ekler=[swek(5),ek("trend cizgisi","son 2 onayli swing dipten (yukselen) / tepeden (alcalan) gecen dogru","standart iki nokta trend cizgisi; cizginin egimi trend yonunu verir"),ek("dokunma toleransi","0.2 x ATR14, kapanis cizginin trend tarafinda","dokunma icin tolerans gerekli")],ozet=ozet)
tl("2866","Fiyat trend cizgisine geri cekildiginde trend yonunde islem ara.")
tl("15811","Yukselis trendinde trend cizgisindeki destek noktasi long girisi, dusus trendinde cizgideki dayanak short girisi verir.")

add("12483",yon="long",giris_tipi="limit",emir=20,giris_long=SW(5)+"The most recent confirmed swing is a swing high at bar b (B = high[b]); A = low of the last confirmed swing low before b. Uptrend: B > high of the previous confirmed swing high and A > low of the previous confirmed swing low (HH + HL). At the confirmation bar t = b+5, if close[t] > L618, place buy limit. Cancel after 20 bars, or if high > B, or if low < L786.",
 seviye_long="L618 = B - 0.618*(B-A)",stop="L786 - 1 tick, L786 = B - 0.786*(B-A). "+TICK,hedef="B",cikis="yok",filtre="yok",parametreler={"swing_N":5,"giris_fib":0.618,"stop_fib":0.786},
 ekler=[swek(5,"Fibonacci salinim noktalari"),ek("yukselis trendi","yukselen tepe + yukselen dip (HH+HL)","Dow teorisi trend tanimi"),ek("emir omru","20 bar veya yapi bozulana kadar","limit emir icin ust sinir"),TICKEK],
 ozet="Yukselis trendinde %61.8 geri cekilmede long; stop %78.6 altinda, hedef onceki yuksek seviye.")

add("6190",yon="both",giris_tipi="kapanis",giris_long=SW(5)+"Up leg: most recent confirmed swing is a swing high at bar b (B = high[b]); A = low of the last confirmed swing low before b; L618 = B - 0.618*(B-A). For t >= b+5 while min(low[b+1..t]) > A and max(high[b+1..t]) <= B: low[t] <= L618 and close[t] > L618. First such bar per leg.",
 giris_short="Down leg: most recent confirmed swing is a swing low at bar b (B = low[b]); A = high of the last confirmed swing high before b; L618 = B + 0.618*(A-B). While max(high[b+1..t]) < A and min(low[b+1..t]) >= B: high[t] >= L618 and close[t] < L618. First such bar per leg.",
 stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="yok",parametreler={"swing_N":5,"fib":0.618},
 ekler=[swek(5,"Fibonacci salinim noktalari"),ek("yon ve tetik","yukari bacakta seviyeye inip ustunde kapanis = long; asagi bacakta seviyeye cikip altinda kapanis = short","kitabin 'ustunde/altinda kapanis' kurali; geri cekilmenin trend yonunde reddi")],
 ozet="Kural 3: mumun %61.8 Fib seviyesinin ustunde/altinda kapanmasini bekle.")

add("PA-YAP-03",yon="both",giris_tipi="limit",emir=20,giris_long=ATR+SW(5)+"Bull BOS at bar i: close[i] > SHv and close[i-1] <= SHv, where SHv = high of the most recent confirmed swing high. After the BOS place a buy limit at SHv (retest of the broken level), valid 20 bars; cancel if close < SLv, where SLv = low of the most recent confirmed swing low at bar i.",
 giris_short="Bear BOS: close[i] < SLv and close[i-1] >= SLv; sell limit at SLv, valid 20 bars; cancel if close > SHv.",seviye_long="SHv",seviye_short="SLv",
 stop="long: SLv - 0.2*ATR14[i]; short: SHv + 0.2*ATR14[i]",hedef="yok",cikis="long: exit at the close of the bar where a new swing high formed after entry is confirmed; short: at confirmation of a new swing low formed after entry",filtre="yok",parametreler={"swing_N":5,"emir_bar":20,"stop_tampon_atr":0.2},
 ekler=[swek(5,"'derin' salinim"),ek("geri cekilme girisi","kirilan seviyenin retesti (limit)","katalog girisi baska kartlara birakiyor; kirilim-retest en yalin karsilik"),ek("stop","son derin swing dip/tepe otesi 0.2 x ATR","PA-STP-01 bu satirda tanimsiz; yapi stopu"),ek("hedef","giristen sonra olusan yeni derin salinimin onaylandigi barda cikis","'yeni derin salinim' onceden bilinemez"),ek("zaman dilimi","test edilen periyot","katalog HTF 4s/1g diyor; her periyot kendi yapisiyla"),ek("CHoCH","kullanilmadi","katalog: tek basina uyari")],
 ozet="Boga BOS: kapanis son derin swing tepenin ustunde (ayi tersi); BOS aninda girilmez, geri cekilme beklenir; hedef yeni derin salinim.")

add("PA-KIR-06",yon="both",giris_tipi="kapanis",giris_long=ATR+SW(5)+"Inverse H&S: three consecutive confirmed swing lows S1, Hd, S2 (in time order) with low[Hd] < low[S1], low[Hd] < low[S2], |low[S1]-low[S2]| <= 0.5*ATR14[S2+5]. P1 = bar of max high between S1 and Hd, P2 = bar of max high between Hd and S2. Neckline NL[k] = high[P1] + (high[P2]-high[P1])/(P2-P1)*(k-P1). Signal: first bar t >= S2+5 with close[t] > NL[t], provided min(low[S2+1..t]) >= low[S2] and t <= S2+50.",
 giris_short="H&S: three consecutive confirmed swing highs S1, Hd, S2 with high[Hd] > high[S1], high[Hd] > high[S2], |high[S1]-high[S2]| <= 0.5*ATR14[S2+5]. T1 = bar of min low between S1 and Hd, T2 = bar of min low between Hd and S2. NL[k] = low[T1] + (low[T2]-low[T1])/(T2-T1)*(k-T1). Signal: first bar t >= S2+5 with close[t] < NL[t], provided max(high[S2+1..t]) <= high[S2] and t <= S2+50.",
 stop="short: high[S2] + 0.2*ATR14[t]; long: low[S2] - 0.2*ATR14[t]",hedef="short: NL[t] - (high[Hd] - NL[Hd]); long: NL[t] + (NL[Hd] - low[Hd])",cikis="yok",filtre="yok",parametreler={"swing_N":5,"omuz_tolerans_atr":0.5,"stop_tampon_atr":0.2,"max_bekleme":50},
 ekler=[swek(5),ek("giris varyanti","boyun cizgisi otesinde ilk kapanista piyasa (PA)","iki varyanttan tam tanimli olan"),ek("boyun kirilimi icin azami bekleme","sag omuzdan sonra 50 bar","formasyonun gecerlilik siniri gerekli"),ek("ters bas-omuz","simetrik tanim","katalog yon 'her ikisi' diyor, formul yalniz tepe icin verilmis")],
 ozet="Uc swing tepe S1, H, S2 (H en yuksek, omuzlar 0.5 ATR icinde); boyun alti ilk kapanista gir; stop sag omuz ustu + 0.2 ATR; hedef boyun - (H - boyun).")

add("15013",yon="short",giris_tipi="kapanis",giris_short=SW(5)+"Structure swings use N=5; the lower-high confirmation uses N=2 (same definition with 2). S = low of the most recent confirmed swing low (N=5); PH = max(high) between that swing low bar and the break bar. Break bar b: close[b] < S and close[b-1] >= S. After b, the first confirmed swing high (N=2) at bar p > b with high[p] < PH: signal at its confirmation bar t = p+2, if t <= b+30 and close[t] < high[p].",
 stop=SS_,hedef="entry - 2*(stop - entry)",cikis="yok",filtre="yok",parametreler={"swing_N":5,"teyit_N":2,"max_bekleme":30},
 ekler=[swek(5,"destek = son onayli swing dip"),ek("dusuk zirve teyidi","2-bar fraktal swing tepe, onay barinin kapanisinda short","yukselise satmak icin en erken mekanik teyit"),ek("azami bekleme","kirilimdan sonra 30 bar","kurulum gecerlilik siniri")],
 ozet="Destekten sicrayamayip altina dusen hissede, daha dusuk zirve yapan bir sonraki yukselisi bekle ve o yukselise short ac.")

DIR="Direction state on a timeframe (swings with N=3 on that timeframe's bars): dir becomes bull at a bar whose close > high of the most recent confirmed swing high (bullish BOS), becomes bear at a bar whose close < low of the most recent confirmed swing low (bearish BOS), otherwise unchanged. "
add("12171",yon="both",giris_tipi="kapanis",giris_long=SW(3)+DIR+"Signal timeframe = tested timeframe; higher timeframes HTF = those of {4h, 1d, 1w} strictly above the tested timeframe (15m and 1h: 4h,1d,1w; 4h: 1d,1w; 1d: 1w), each evaluated on its last fully closed bar. Signal: at bar t the tested-timeframe dir changes from bear to bull (bullish BOS) and dir of every HTF is bull.",
 giris_short="Tested-timeframe dir changes from bull to bear at bar t and dir of every HTF is bear.",stop=DSTOP_B,hedef=DT_B,cikis="yok",filtre="included in entry (HTF direction)",parametreler={"swing_N":3,"HTF":["4h","1d","1w"]},
 ekler=[ek("zaman dilimi yonu","son BOS'un yonu (kapanisin son onayli swing tepe/dibini asmasi), swing N=3","kitap BOS ile yon donusu tanimliyor; fraktal 3 yaygin"),ek("zaman dilimi eslemesi","sinyal = test periyodu; ust periyotlar 4h/1d/1w'den daha buyuk olanlar","kitap H1 + H4/D/W kullaniyor; diger test periyotlarina genelleme"),ek("short","simetrik (ust periyotlar ayi, alt periyot ayi BOS)","kitap 'her zaman PRO TREND' diyor, ornek yukselis icin")],
 ozet="W/D/H4 boga, H1 ayi ise H1'de onayli BOS ile boga yonune donmesini bekle ve trend yonunde islem yap.")

add("8077",yon="long",giris_tipi="kapanis",giris_long=SW(5)+TLD+"Signal: close[t] > TL[t] and close[t-1] > TL[t-1] and close[t-2] <= TL[t-2] (second consecutive bar above the down trendline).",
 stop=DSTOP_L,hedef=DT_L,cikis="yok",filtre="Weekly and monthly swing trends both up. Trend on 1w and on 1M (calendar-month, UTC) bars, swings with fractal N=2 on that timeframe, last fully closed bar: trend is up from a bar whose close > high of the most recent confirmed swing high, down from a bar whose close < low of the most recent confirmed swing low, otherwise unchanged.",parametreler={"swing_N":5,"ust_periyot_swing_N":2},
 ekler=[swek(5),ek("dusus trend cizgisi","son 2 onayli swing tepeden (alcalan)","standart iki nokta cizgisi"),ek("'cizgi uzerinde iki cubuk'","art arda 2 barin kapanisi cizginin ustunde","kapanis teyidi"),ek("haftalik/aylik salinim trendi","son swing tepe/dip kirilimina gore yon, 2-bar fraktal","Gann salinim grafigi mantigi: trend son salinim tepesi asilinca yukari")],
 ozet="Haftalik ve aylik salinim trendleri yonunde, asagi trend cizgisinin uzerinde islem goren iki cubuk firsat sinyali verir.")

ST={"breakout","pullback","trend_takip","momentum","ortalamaya_donus","sahte_kirilim"}
out=[]
for r in rows:
    k=S[r["kural_no"]]
    stil=r.get("stil","breakout")
    assert stil in ST,(r["kural_no"],stil)
    pend=k["giris_tipi"]!="kapanis"
    o={"kural_no":r["kural_no"],"kod":"PA_"+r["kural_no"],"kitap":r["kitap_adi"],"sayfa":r["sayfa"],"stil":stil,"kodlanabilir":True,"neden_kodlanamaz":"",
       "yon":k["yon"],"giris_tipi":k["giris_tipi"],"emir_gecerlilik_bar":k.get("emir",1) if pend else 1,
       "giris_long":k.get("giris_long",""),"giris_short":k.get("giris_short",""),"seviye_long":k.get("seviye_long",""),"seviye_short":k.get("seviye_short",""),
       "stop":k["stop"],"hedef":k["hedef"],"cikis":k["cikis"],"filtre":k["filtre"],"parametreler":k["parametreler"],"fable_ekleri":k["ekler"],"kitap_ozeti":k["ozet"]}
    if o["yon"]=="long": assert o["giris_long"] and not o["giris_short"],r["kural_no"]
    if o["yon"]=="short": assert o["giris_short"] and not o["giris_long"],r["kural_no"]
    if o["yon"]=="both": assert o["giris_long"] and o["giris_short"],r["kural_no"]
    if pend: assert o["seviye_long"] or o["seviye_short"],r["kural_no"]
    out.append(o)
assert len(S)==len(rows)==len(out)
open(B+'spec/parti5.jsonl','w').write("".join(json.dumps(o,ensure_ascii=False)+"\n" for o in out))
