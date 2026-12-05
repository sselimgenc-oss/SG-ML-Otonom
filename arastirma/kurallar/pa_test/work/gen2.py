import json
D='/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/d1/'
inp=[json.loads(l) for l in open(D+'girdi/parti2.jsonl',encoding='utf-8') if l.strip()]
S={}
SW=lambda n:f"Onayli swing tepe SH({n}): bar i icin high[i] > max(high[i-{n}..i-1]) ve high[i] > max(high[i+1..i+{n}]); swing dip SL({n}) aynasi (low[i] < min(...)). t aninda yalniz i <= t-{n} olan swingler bilinir (look-ahead yok). "
YTL="YTL(x) = low[a] + (low[b]-low[a])/(b-a)*(x-a); a<b = t aninda bilinen son iki onayli swing dip SL(5), kosul low[b] > low[a] (yukselen cizgi). "
DTL="DTL(x) = high[a] + (high[b]-high[a])/(b-a)*(x-a); a<b = t aninda bilinen son iki onayli swing tepe SH(5), kosul high[b] < high[a] (alcalan cizgi). "
TICK="tik = sembolun Binance tickSize degeri"
DS_L="entry - 1.5*ATR14[t]"; DS_S="entry + 1.5*ATR14[t]"
DS_B="long: entry - 1.5*ATR14[t]; short: entry + 1.5*ATR14[t] (t = sinyal bari)"
T2="entry + 2*(entry - stop) (long) / entry - 2*(stop - entry) (short)"
E_DEF={"kriter":"stop ve hedef","deger":"stop 1.5*ATR14, hedef 2R","gerekce":"kitap stop/hedef vermiyor; sahibin onayli genel kriteri uygulandi"}
E_ATR={"kriter":"ATR periyodu","deger":"ATR14 (Wilder)","gerekce":"standart ATR periyodu"}
def ek(k,d,g): return {"kriter":k,"deger":d,"gerekce":g}
def sw_ek(n,why="standart fraktal pivot"): return ek("swing tanimi",f"{n} bar sol / {n} bar sag fraktal, sag taraf tamamlaninca onayli",why)
def add(no,**k):
    d=dict(yon="long",giris_tipi="kapanis",emir_gecerlilik_bar=0,giris_long="",giris_short="",seviye_long="",seviye_short="",stop="",hedef="",cikis="yok",filtre="yok",parametreler={},fable_ekleri=[],kitap_ozeti="",kodlanabilir=True,neden_kodlanamaz="",stil=None)
    d.update(k); S[no]=d

add("3042",yon="both",
 giris_long="close[t] > max(close[t-40..t-1])",
 giris_short="close[t] < min(close[t-40..t-1])",
 stop="yok",hedef="yok",cikis="ters sinyal: long pozisyon giris_short kosulu olusunca kapanir (ve short acilir); short pozisyon giris_long olusunca kapanir (ve long acilir)",
 parametreler={"N":40},
 fable_ekleri=[ek("cikis","ters sinyalde kapat ve don","kitap ayni kuralda hem alim hem satis sinyalini tanimliyor, baska cikis vermiyor; kanal kirilimi klasik olarak dur-ve-don calisir. Bu nedenle ATR stop/2R varsayilani yerine ters sinyal kullanildi")],
 kitap_ozeti="Kapanis son 40 gunun en yuksek kapanisi oldugunda al, son 40 gundeki tum kapanislardan dusuk kapandiginda sat (40 gunluk kanal kirilimi).")

CAM="Camarilla (onceki gercek UTC gununun H,L,C degerleriyle; bar t'nin ait oldugu UTC gunu icin sabit): H3 = C + (H-L)*1.1/4, H4 = C + (H-L)*1.1/2, L3 = C - (H-L)*1.1/4, L4 = C - (H-L)*1.1/2. "
add("16060",yon="short",
 giris_short=CAM+"Sinyal: high[t] >= H3 ve close[t] < H3 (fiyat H3'e/ustune cikmis ve bar H3 altinda kapanmis).",
 stop="H4 (sinyal barinin UTC gununun H4 seviyesi; fiyat >= H4 olunca stop)",
 hedef="L3 (ayni UTC gununun L3 seviyesi)",
 parametreler={"camarilla_carpan":1.1},
 fable_ekleri=[ek("'H3 altina dusme' tanimi","high[t] >= H3 ve close[t] < H3","kitap kapanis/fitil ayrimi yapmiyor; 'altina dusmek' icin fiyatin once H3'te/ustunde olmasi gerekir, teyit bar kapanisiyla alinir (emir tipi verilmedigi icin kapanista piyasa girisi)"),
  ek("H4 ustu stop tamponu","tampon yok, stop = H4","kitap tampon miktari vermiyor; eklenmedi"),
  ek("seviyelerin sabitlenmesi","giris gunundeki H4/L3 pozisyon boyunca sabit","Camarilla seviyeleri gunluktur; pozisyon ertesi gune tasarsa giris gununun seviyeleri korunur")],
 kitap_ozeti="Fiyat H3 cizgisinin altina dustugunde short ac; hedef L3, stop H4'un ustu.")

add("9554",yon="both",
 giris_long="close[t] > max(close[t-5..t-1])",
 giris_short="close[t] < min(close[t-5..t-1])",
 stop="yok",hedef="yok",cikis="ters sinyal (long iken giris_short olusursa kapat ve short ac; tersi ayni). Aksi halde pozisyon korunur.",
 parametreler={"N":5},
 fable_ekleri=[ek("'onceki 5 gunun maksimumu/minimumu'","onceki 5 barin en yuksek/en dusuk KAPANISI","sahibin onayli kriteri: kitap high/low demedikce kapanis bazli")],
 kitap_ozeti="Bugunku kapanis onceki 5 gunun maksimumundan yuksekse long, minimumundan dusukse short; aksi halde mevcut pozisyon korunur.")

add("7056",yon="both",
 giris_long="close[t] > close[t-12] ve close[t-1] <= close[t-13] (12 barlik getirinin isareti pozitife dondu)",
 giris_short="close[t] < close[t-12] ve close[t-1] >= close[t-13] (12 barlik getirinin isareti negatife dondu)",
 stop="yok",hedef="yok",cikis="ters sinyal (12 barlik getiri isareti degisince kapat ve ters yone gec)",
 parametreler={"N":12},
 fable_ekleri=[ek("sinyal ani","isaretin degistigi bar (kenar tetikli)","kitap pozisyonu yalnizca isaretle belirliyor; her barda yeniden giris/piramit olusmamasi icin isaret degisimi sinyal sayildi"),
  ek("cikis","isaret tersine donunce","pozisyon yonunu yalnizca getiri isareti belirledigi icin ATR stop/2R yerine ters sinyal"),
  ek("12 ay","12 bar","sahibin onayli kriteri: N ay = N bar")],
 kitap_ozeti="Yalnizca 12 aylik getirinin isareti pozisyonu belirler: pozitifse long, negatifse short (zaman serisi momentumu).")

add("PA-SDR-08",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long="Bolge (alt golge basinc bolgesi): ardisik uc bar k-2,k-1,k icin kesisim = min(min(open,close)[k-2..k]) - max(low[k-2..k]) >= T; T = 0.10*ATR14[k] (15m) veya 0.20*ATR14[k] (1h,4h,1d). zl = min(low[k-2..k]), zh = min(min(open,close)[k-2..k]). Bolge atlanir eger max(high[k-9..k]) - min(low[k-9..k]) <= 3*ATR14[k] (tikaniklik). Bolge gecersiz olur: k'dan sonra herhangi bir barda close < zl, veya bolge 20 bardan eski. Kurulum bari j (k < j <= k+20, bolge icin ilk uygun bar): close[j] > open[j], low[j] <= zh, high[j] >= zl, close[j] > zh. Sinyal bari t = j; emir j kapaninca verilir. Her bolge bir kez kullanilir.",
 giris_short="Ayna (ust golge): kesisim = min(high[k-2..k]) - max(max(open,close)[k-2..k]) >= T. zh = max(high[k-2..k]), zl = max(max(open,close)[k-2..k]). Tikaniklik ve 20 bar omru ayni. Gecersiz: close > zh. Kurulum bari j: close[j] < open[j], high[j] >= zl, low[j] <= zh, close[j] < zl.",
 seviye_long="high[j] + 1 tik (buy-stop, yalniz j+1 barinda gecerli)",
 seviye_short="low[j] - 1 tik (sell-stop, yalniz j+1 barinda gecerli)",
 stop="long: low[j] - 1 tik; short: high[j] + 1 tik",
 hedef=T2,
 parametreler={"T_15m":"0.10*ATR14","T_1h_ustu":"0.20*ATR14","bolge_omru_bar":20,"tikaniklik_M":10,"tikaniklik_esik":"3*ATR14"},
 fable_ekleri=[E_ATR,ek("tik",TICK,"katalog 'tik' diyor, borsa adimi kullanildi"),
  ek("tikaniklik tanimi","son 10 barin toplam araligi <= 3*ATR14","katalog 'tikaniklik icinde olusan bolge atlanir' diyor ama tanim vermiyor; ayni katalogdaki birikim tanimi (PA-TRD-04) kullanildi"),
  ek("bolge omru","20 bar, ilk kurulumda tuketilir","katalog sure vermiyor; kodlanabilirlik icin sonlu pencere gerekli"),
  ek("'bolgeyi kesen bar'","low[j] <= zh ve high[j] >= zl, j bolge barlarindan sonra","bar araliginin bolgeyle kesismesi; bolge olustuktan sonraki donus bari")],
 kitap_ozeti="Uc ardisik barin alt (ust) golgeleri en az T kadar kesisiyorsa basinc bolgesi olusur; bolgeyi kesip zh ustunde kapanan boga bari sonrasi high+tik buy-stop, stop low-tik, hedef 2R (ust golge icin ayna).")

add("PA-KIR-07",yon="both",giris_tipi="stop",emir_gecerlilik_bar=3,
 giris_long=SW(3)+"Direk: A = onayli SH(3) bari; direk = high[A] - min(low[A-20..A]) >= 3*ATR14[A]. Konsolidasyon: A'dan (dahil) sonraki onayli swingler; ust cizgi U(x) = A'dan itibaren son iki SH(3)'ten gecen dogru (ilki A olabilir), alt cizgi Lw(x) = A'dan sonraki son iki SL(3)'ten gecen dogru. Kosullar: min(low[A..b]) > high[A] - 0.5*direk; b - A <= 40. Kirilim bari b: close[b] > U(b) ve close[b-1] <= U(b-1) (cizgiler b aninda bilinen swinglerle sabitlenir). Retest+tutunma bari r (b < r <= b+10): low[r] <= U(r) + 0.2*ATR14[r] ve close[r] > U(r); b+1..r arasinda close < Lw(.) yok. Sinyal bari t = ilk r.",
 giris_short="Ayna: A = onayli SL(3); direk = max(high[A-20..A]) - low[A] >= 3*ATR14[A]; alt cizgi A'dan itibaren son iki SL(3), ust cizgi A'dan sonraki son iki SH(3); max(high[A..b]) < low[A] + 0.5*direk; kirilim close[b] < Lw(b) ve close[b-1] >= Lw(b-1); retest r: high[r] >= Lw(r) - 0.2*ATR14[r] ve close[r] < Lw(r); arada close > U(.) yok.",
 seviye_long="high[r] + 0.1*ATR14[r] (buy-stop)",
 seviye_short="low[r] - 0.1*ATR14[r] (sell-stop)",
 stop="long: min(low[A..r]) - 0.2*ATR14[r]; short: max(high[A..r]) + 0.2*ATR14[r]",
 hedef="long: entry + (max(high[A..b]) - min(low[A..b])); short: entry - (max(high[A..b]) - min(low[A..b]))",
 parametreler={"swing_N":3,"direk_min":"3*ATR14","direk_pencere":20,"max_konsolidasyon_bar":40,"retest_pencere":10,"retest_tolerans":"0.2*ATR14","giris_tampon":"0.1*ATR14","stop_tampon":"0.2*ATR14"},
 fable_ekleri=[E_ATR,sw_ek(3,"kisa konsolidasyonlarda cizgi basina 2 dokunus bulabilmek icin kucuk fraktal"),
  ek("'guclu trend bacagi'","20 bar icinde >= 3*ATR14 hareket","katalog esik vermiyor; direk icin yaygin ATR kati"),
  ek("konsolidasyon siniri","direk geri alimi < %50, uzunluk <= 40 bar","bayrak/flama standart tanimi: sig ve kisa duzeltme"),
  ek("retest tanimi","10 bar icinde cizgiye 0.2*ATR yaklasip disinda kapanis","katalog 'retest + tutunma' diyor; tolerans katalogdaki cizgi testi (PA-SDR-06) ile ayni"),
  ek("emir omru","3 bar","katalog vermiyor"),
  ek("hedef secimi","konsolidasyon yuksekligi (cizgiler arasi mesafe)","katalog 'cizgiler arasi mesafe veya direk' diyor; tek ve daha temkinli olan secildi"),
  ek("varyant","yalniz ana varyant (retest girisi); dar kama/NR ve erken giris kodlanmadi","katalog bunlari ayri varyant sayiyor")],
 kitap_ozeti="Guclu trend bacagindan sonra her birine en az 2 dokunuslu iki cizgi arasinda konsolidasyon; trend yonunde kapanisla kirilim, kirilan cizginin retesti ve tutunma sonrasi stop emriyle giris; stop konsolidasyonun karsi ucu - 0.2 ATR, hedef cizgiler arasi mesafe.")

add("16056",yon="both",
 giris_long="P = (H+L+C)/3, onceki gercek UTC gununun H,L,C'si (klasik floor pivot). Sinyal: close[t] > P ve NOT(bar t-1 ayni UTC gununde ve close[t-1] > P) (gunun ilk bari pivot ustunde kapanir veya gun icinde asagidan yukari gecer).",
 giris_short="close[t] < P ve NOT(bar t-1 ayni UTC gununde ve close[t-1] < P)",
 stop=DS_B,hedef=T2,
 fable_ekleri=[E_DEF,E_ATR,ek("sinyal ani","gun icinde pivotun ilgili tarafina ilk gecis/ilk kapanis (kenar tetikli)","kitap durum kosulu veriyor (pivot ustunde long, altinda short); her barda tekrar giris olmamasi icin gecis ani alindi")],
 kitap_ozeti="Fiyat pivot cizgisinin dogru tarafinda olmali: pivotun altindayken short, ustundeyken long.")

add("14941",yon="long",
 giris_long="Lv = max(high[t-20..t-1]). Sinyal: (high[t]-low[t]) >= 2*(high[t-1]-low[t-1]) ve close[t] > Lv ve (high[t] - Lv) >= 0.5*(high[t]-low[t]).",
 stop=DS_L,hedef="entry + 2*(entry - stop)",
 cikis="close[x] < Lv (giristen sonraki herhangi bir barda kapanis kirilan seviyenin altina donerse cik; Lv giris anindaki degerde sabit)",
 parametreler={"seviye_lookback":20,"aralik_kati":2,"seviye_ustu_oran":0.5},
 fable_ekleri=[ek("kirilan seviye","onceki 20 barin en yuksek high'i","kitap alintisi 'kirilma noktasi'ni tanimlamiyor; standart 20 barlik zirve"),
  ek("yon","yalniz long","alinti yukari kirilimi ('araligin ustunde') tarif ediyor; ayna eklenmedi"),
  ek("'Birincil Bolgeyi tutun'","kapanis Lv altina donerse cikis","kitap ifadesi kirilan bolgenin korunmasi; mekanik karsiligi seviye altinda kapanis"),
  E_DEF,E_ATR,
  ek("haber filtresi","uygulanmadi","haber verisi yok; mekaniklestirilemez")],
 kitap_ozeti="Genis aralikli kirilim bari: kirilim gununun araligi onceki gunun iki kati ve aralign en az %50'si kirilma noktasinin ustunde; birincil bolge korunmali, bar haber kaynakli olmamali.")

LAT="Yanal kanal: KH = max(high[t-19..t]), KL = min(low[t-19..t]); yanallik kosulu ADX14[t] < 20. "
add("1605",yon="short",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_short=LAT+"Sinyal (her bar kapanisinda yeniden degerlendirilir): ADX14[t] < 20 ise t+1 bari icin sell-stop verilir.",
 seviye_short="KL - 1 tik = min(low[t-19..t]) - 1 tik",
 stop=DS_S,hedef="entry - 2*(stop - entry)",
 parametreler={"kanal_N":20,"ADX_periyot":14,"ADX_esik":20},
 fable_ekleri=[ek("yanal kanal","son 20 barin high/low'u (Donchian 20)","kitap alintisi kanal periyodu vermiyor; standart 20"),
  ek("yanallik","ADX14 < 20","'yanal' icin en yaygin kabul gormus olcut"),
  ek("giris emri","alt kenarin 1 tik altinda sell-stop","kitap 'kirilma mumu olusurken, fiyat alt kenarin altina dustugunde' diyor = bar ici giris"),
  ek("tik",TICK,""),E_DEF,E_ATR],
 kitap_ozeti="Fiyatlar icinde bulunduklari yanal kanalin alt kenarinin altina dustugunde, kirilma mumu olusurken short gir.")

add("2120",yon="both",
 giris_long="close[t] > max(high[t-20..t-1])",
 giris_short="close[t] < min(low[t-20..t-1])",
 stop=DS_B,hedef=T2,parametreler={"kanal_N":20},
 fable_ekleri=[ek("fiyat kanali","Donchian 20 (onceki 20 barin high/low'u)","kitap kanali tanimlamiyor; standart fiyat kanali"),
  ek("kanaldan cikis","kanal disinda kapanis","emir tipi verilmedigi icin kapanis teyidi"),
  ek("yon","her iki yon","kitap 'kanaldan cikarsa' diyor, yon ayirmiyor"),E_DEF,E_ATR],
 kitap_ozeti="Piyasa fiyat kanalindan cikarsa opsiyon kazanir, cikmazsa kaybeder (kanal kirilimi bahsi).")

RS5=SW(5)+"R = t aninda bilinen en son onayli SH(5)'in high'i; Sup = en son onayli SL(5)'in low'u. "
add("2393",yon="both",
 giris_long=RS5+"Sinyal: close[t] > R ve close[t-1] <= R.",
 giris_short="close[t] < Sup ve close[t-1] >= Sup.",
 stop=DS_B,hedef=T2,parametreler={"swing_N":5},
 fable_ekleri=[sw_ek(5),ek("destek/direnc","en son onayli swing dip/tepe","kitap yontem vermiyor; standart yatay S/R"),ek("kirilim teyidi","kapanis","emir tipi yok"),E_DEF,E_ATR],
 kitap_ozeti="Fiyat direncin ustune cikmaya basladiginda long, destegin altina dustugunde short (kopus ticareti).")

add("3115",yon="both",
 giris_long="BS[t] (kirilim istatistigi): ku = close[t]'den dusuk kapanisli ardisik onceki bar sayisi (close[t-1], close[t-2], ... geriye dogru ilk close >= close[t] gorulene kadar; ust sinir 250); kd = close[t]'den yuksek kapanisli ardisik onceki bar sayisi (ilk close <= close[t] gorulene kadar; ust sinir 250). BS[t] = +ku eger ku > 0; = -kd eger kd > 0; aksi 0. Sinyal: BS[t] > 20 ve BS[t] > max(BS[t-40..t-1]).",
 giris_short="BS[t] < -20 ve BS[t] < min(BS[t-40..t-1]).",
 stop="yok",hedef="yok",cikis="ters sinyal (dur-ve-don)",
 parametreler={"esik":20,"lookback":40,"BS_max_geri":250},
 fable_ekleri=[ek("Ikinci Dereceden Breakout istatistigi formulu","bugunku kapanis kac gunun en yuksek kapanisiysa +o sayi, kac gunun en dusuk kapanisiysa -o sayi","alintida formul yok; Kestner'in kitabindaki tanim hafizadan yeniden kuruldu (esiklerin +20/-20 'gun sayisi' olmasi bununla tutarli). Kitap sayfasindan teyit edilmeli"),
  ek("geri sayim ust siniri","250 bar","hesabin sonlu olmasi icin"),
  ek("cikis","ters sinyal","kitap long ve short kurulumu simetrik veriyor, ayri cikis yok")],
 kitap_ozeti="Ikinci Dereceden Breakout istatistigi hem son 40 gunun en yuksek degeri hem 20'nin ustundeyse long; hem son 40 gunun en dusugu hem -20'nin altindaysa short.")

add("15764",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=SW(3)+"R = en son onayli SH(3) high'i. Sinyal (her bar kapanisinda): close[t] < R; risk = 1.0*ATR14[t]; hedef adaylari = son 200 bardaki onayli SH(3) high'larindan R'den buyuk olanlar, kucukten buyuge ilk iki tanesi; (aday - R)/risk >= 2 olan ilk aday hedef secilir; hicbiri saglamiyorsa emir verilmez.",
 giris_short="Sup = en son onayli SL(3) low'u. close[t] > Sup; risk = 1.0*ATR14[t]; adaylar = son 200 bardaki SL(3) low'larindan Sup'tan kucuk olanlar, buyukten kucuge ilk iki; (Sup - aday)/risk >= 2 olan ilk aday; yoksa emir yok.",
 seviye_long="R (buy-stop)",seviye_short="Sup (sell-stop)",
 stop="long: R - 1.0*ATR14[t]; short: Sup + 1.0*ATR14[t]",
 hedef="secilen aday S/R seviyesi (yukaridaki kural)",
 parametreler={"swing_N":3,"stop_ATR":1.0,"min_RR":2,"SR_lookback":200},
 fable_ekleri=[sw_ek(3),ek("10-15 pip stop","1.0*ATR14 (seviyeden)","pip kriptoya tasinamaz; forex majorlerinde 1 saatlik ATR yaklasik 10-20 pip oldugundan ATR karsiligi"),
  ek("hedef S/R","giris yonundeki en yakin 1. veya 2. swing seviyesi, odul/risk >= 2 sarti","kitap: hedef 1. veya 2. en yakin onemli S/R ve oran 2'den iyi olmali"),
  ek("haber kosulu","uygulanmadi","haber takvimi verisi yok"),
  ek("zaman dilimi","kitap 1 saatlik; diger test dilimlerinde ayni kural","test plani"),E_ATR],
 kitap_ozeti="1 saatlik grafikte onemli destek/direnc; fiyat daha yuksek tepe / daha dusuk dip seviyesine ulasir ulasmaz gir, stop seviyeden 10-15 pip, hedef 1. veya 2. en yakin onemli S/R, odul/risk 2'den iyi olmali.")

TOUCH_L="Dokunma: low[t] <= Sup + 0.25*ATR14[t] ve close[t] > Sup ve low[t-1] > Sup + 0.25*ATR14[t-1] (ilk dokunus). "
add("15917",yon="both",
 giris_long=RS5+TOUCH_L,
 giris_short="high[t] >= R - 0.25*ATR14[t] ve close[t] < R ve high[t-1] < R - 0.25*ATR14[t-1].",
 stop=DS_B,hedef=T2,parametreler={"swing_N":5,"tolerans":"0.25*ATR14"},
 fable_ekleri=[sw_ek(5),ek("destek/direnc","en son onayli swing dip/tepe","kitap tanim vermiyor"),ek("'ulasma' toleransi","0.25*ATR14, seviye kapanisla kirilmamis, ilk dokunus","tam fiyat esitligi nadir; ATR'ye oranli kucuk tolerans"),E_DEF,E_ATR],
 kitap_ozeti="Fiyat destek seviyesine ulastiginda alim, direnc seviyesine ulastiginda satis firsati.")

add("16061",yon="long",
 giris_long=CAM+"Sinyal: low[t] <= L3 ve close[t] > L3.",
 stop="L4 (sinyal barinin UTC gununun L4 seviyesi; fiyat <= L4 olunca stop)",
 hedef="H3 (ayni UTC gununun H3 seviyesi)",parametreler={"camarilla_carpan":1.1},
 fable_ekleri=[ek("'L3 ustune cikma' tanimi","low[t] <= L3 ve close[t] > L3","fiyatin once L3'te/altinda olmasi ve barin L3 ustunde kapanmasi; emir tipi verilmedigi icin kapanis"),
  ek("L4 alti stop tamponu","tampon yok, stop = L4","kitap miktar vermiyor"),ek("seviyelerin sabitlenmesi","giris gununun L4/H3'u pozisyon boyunca sabit","gunluk seviye")],
 kitap_ozeti="Fiyat L3 cizgisinin ustune ciktiginda long; hedef H3, stop L4'un alti.")

add("4140",yon="long",
 giris_long=SW(5)+"Onemli destek: t aninda bilinen son 100 bardaki onayli SL(5)'lerden en sonuncusu s1 ve ondan onceki bir SL(5) s2 icin |low[s1]-low[s2]| <= 0.5*ATR14[t] (en az 2 dokunuslu seviye); Sup = min(low[s1], low[s2]). Sinyal: low[t] <= Sup + 0.25*ATR14[t] ve close[t] > Sup ve low[t-1] > Sup + 0.25*ATR14[t-1] ve close[t] < SMA20[t].",
 stop=DS_L,hedef="yok",cikis="close[x] >= SMA20[x] (ortalamaya donus gerceklesti)",
 parametreler={"swing_N":5,"kume_tolerans":"0.5*ATR14","dokunma_tolerans":"0.25*ATR14","ortalama":"SMA20","lookback":100},
 fable_ekleri=[sw_ek(5),ek("'onemli' destek","birbirine 0.5*ATR14 yakin en az 2 swing dip","en az iki kez test edilmis seviye standart 'onemli S/R' olcutu"),
  ek("dokunma toleransi","0.25*ATR14, ilk dokunus",""),ek("ortalama","SMA20; cikis kapanis >= SMA20, giris kapanis < SMA20","kitap 'ortalamaya donus bekleyin' diyor; standart 20 periyot ortalama. Fiyat ortalamanin altinda degilse donulecek ortalama yok"),
  ek("stop","1.5*ATR14","kitap vermiyor; sahip varsayilani (hedef yerine kitabin ortalama cikisi)"),E_ATR],
 kitap_ozeti="Fiyat onemli bir destek seviyesine ulastiginda long gir ve fiyatin ortalamaya donmesini bekle.")

add("17114",yon="long",
 giris_long=SW(5)+"Kanal: U(x) = t aninda bilinen son iki onayli SH(5)'ten gecen dogru; Lw(x) = son iki onayli SL(5)'ten gecen dogru; gecerlilik U(t) > Lw(t). Sinyal: close[t] > U(t) ve close[t-1] <= U(t-1).",
 stop="Lw(t) - 1 tik (kanal alt cizgisinin sinyal barindaki degeri)",hedef="entry + 2*(entry - stop)",
 parametreler={"swing_N":5},
 fable_ekleri=[sw_ek(5),ek("kanal","son iki swing tepeden ust cizgi, son iki swing dipten alt cizgi","kitap alintisi cizimi tanimlamiyor; standart iki noktali kanal"),ek("kopus","ust cizgi ustunde kapanis","emir tipi yok"),
  ek("yon","long (ust cizgi kirilimi)","stop 'kanalin altina' dendigi icin islem long"),ek("hedef","2R","kitap hedef vermiyor; sahip varsayilani"),ek("tik",TICK,"")],
 kitap_ozeti="Kuruluma en iyi giris kanalin kopmasidir (giris #2); stop kanalin altina konur.")

add("4553",yon="long",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long="PDL = t+1 barinin ait oldugu UTC gununden onceki gercek UTC gununun en dusuk fiyati. Sinyal (her bar kapanisinda): close[t] < PDL ise t+1 bari icin buy-stop verilir. (1d barlarda kosul olusamaz; kural pratikte 15m/1h/4h icin calisir.)",
 seviye_long="PDL (onceki UTC gununun low'u)",
 stop=DS_L,hedef="entry + 2*(entry - stop)",
 fable_ekleri=[ek("emrin aktiflesmesi","fiyat dunku dibin altinda kapandiktan sonra dunku dipte buy-stop","buy-stop ancak fiyat seviyenin altindayken anlamli; alinti baska kosul icermiyor (kitaptaki kurulumun ADX/gap gibi diger sartlari alintida yok, eklenmedi)"),
  E_DEF,E_ATR],
 kitap_ozeti="Dunku dusuk seviyenin oldugu bolgeye bir buy-stop emri yerlestirilir.")

add("12471",yon="short",
 giris_short=RS5+"Sinyal A (dirence yukselis): high[t] >= R - 0.25*ATR14[t] ve close[t] < R ve high[t-1] < R - 0.25*ATR14[t-1]. Sinyal B (destek alti dusus): close[t] < Sup ve close[t-1] >= Sup. A veya B.",
 stop=DS_S,hedef="entry - 2*(stop - entry)",parametreler={"swing_N":5,"tolerans":"0.25*ATR14"},
 fable_ekleri=[sw_ek(5),ek("S/R","en son onayli swing tepe/dip","kitap tanim vermiyor"),ek("dirence ulasma","0.25*ATR14 tolerans, ilk dokunus, direnc ustunde kapanis yok",""),ek("destek alti","kapanisla kirilim","emir tipi yok"),E_DEF,E_ATR],
 kitap_ozeti="Direnc seviyelerine yukselislerde veya destek seviyelerinin altina dususlerde short acilir.")

add("12956",yon="long",
 giris_long="close[t] > max(close[t-4..t-1])",
 stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"N":4},
 fable_ekleri=[ek("'son birkac hafta'","N = 4 hafta = 4 bar","klasik 4 hafta kurali (Donchian); sahibin onayli kriteri geregi N hafta = N bar. (Not: gunluk barda 4 hafta = 20 bar yorumu da mumkun, sahip kriteri uygulandi)"),
  ek("'en yuksek seviye'","en yuksek kapanis","sahibin kriteri: kitap high demedikce kapanis"),E_DEF,E_ATR],
 kitap_ozeti="Kapanis son birkac haftanin en yuksek seviyesinin ustunde oldugunda satin al.")

add("5119",yon="both",
 giris_long="Pivot araligi (onceki gercek UTC gununun H,L,C'si): P = (H+L+C)/3; BC = (H+L)/2; TC = 2*P - BC; UST = max(TC,BC); ALT = min(TC,BC). ref = close[t-1] eger bar t-1 ayni UTC gunundeyse, degilse open[t]. Sinyal: close[t] > UST ve ref <= UST.",
 giris_short="close[t] < ALT ve ref >= ALT.",
 stop=DS_B,hedef=T2,
 fable_ekleri=[ek("pivot araligi formulu","standart CPR: P, BC=(H+L)/2, TC=2P-BC","kitap alintisi formul vermiyor; yaygin pivot araligi tanimi"),ek("'asma'","aralik disinda kapanisla gecis","emir tipi yok"),E_DEF,E_ATR],
 kitap_ozeti="Piyasa pivot araligini asarsa yon olusur: araligi asagi asarsa satici, yukari asarsa alici olunur.")

add("5861",yon="both",giris_tipi="stop",emir_gecerlilik_bar=3,
 giris_long=SW(5)+DTL+"Sinyal: close[t] > DTL(t) ve close[t-1] <= DTL(t-1).",
 giris_short=YTL+"Sinyal: close[t] < YTL(t) ve close[t-1] >= YTL(t-1).",
 seviye_long="high[t] + 0.1*ATR14[t] (buy-stop)",seviye_short="low[t] - 0.1*ATR14[t] (sell-stop)",
 stop=DS_B,
 hedef="long: son 200 bardaki onayli SH(5) high'larindan entry'den buyuk en yakin olan; yoksa entry + 2*(entry-stop). short: SL(5) low'larindan entry'den kucuk en yakin olan; yoksa entry - 2*(stop-entry).",
 parametreler={"swing_N":5,"tampon":"0.1*ATR14","SR_lookback":200},
 fable_ekleri=[sw_ek(5),ek("trend cizgisi","son iki onayli swingden gecen dogru; alcalan cizgi yukari kirilirsa long, yukselen cizgi asagi kirilirsa short","kitap cizimi tarif etmiyor; standart iki noktali trend cizgisi"),
  ek("'birkac pip' tamponu","kirilim barinin ucundan 0.1*ATR14","pip karsiligi"),ek("emir omru","3 bar","kitap vermiyor"),
  ek("stop","1.5*ATR14","kitap stopu tutma suresine birakiyor, deger yok; sahip varsayilani"),
  ek("hedef","bir sonraki swing S/R, yoksa 2R","kitap: sonraki engel (S/R)"),E_ATR],
 kitap_ozeti="Fiyatin trend cizgisinin otesinde kapanmasini bekle; fiyat kirilma seviyesini birkac pip astiginda piyasa/stop emriyle gir; hedef bir sonraki engel (trend cizgisi veya S/R).")

add("6981",yon="long",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long="adim = 10^(floor(log10(close[t])) - 1) (ornek: fiyat 680 -> adim 10; 97000 -> 1000; 0.25 -> 0.01). NN = (floor(close[t]/adim) + 1)*adim (kapanisin ustundeki ilk dogal sayi). Sinyal: her bar kapanisinda t+1 icin NN'de buy-stop verilir.",
 seviye_long="NN = (floor(close[t]/adim)+1)*adim",
 stop="baslangic: entry - adim. Iz suren: stop = floor(max(high[giris..x])/adim)*adim - adim (fiyat her yeni daha yuksek dogal sayiya ulastiginda stop bir adim yukselir; stop asla dusmez). adim giriste sabitlenir.",
 hedef="yok",cikis="yok (yalniz iz suren stop)",
 parametreler={"adim":"10^(floor(log10(fiyat))-1)"},
 fable_ekleri=[ek("dogal sayi adimi","fiyatin basamak degerinin onda biri: 10^(floor(log10(fiyat))-1)","kitap ornegi soya 680/690 (adim 10 sent, fiyatin ~%1.5'i); ayni kural her enstrumana olceklenir ve kitap ornegini aynen uretir"),
  ek("10 sentlik stop/iz","1 adim","kitapta stop mesafesi dogal sayi adimina esit"),
  ek("yon","yalniz long","giris alintisi long alim-durdurmayi tarif ediyor")],
 kitap_ozeti="Bir sonraki daha yuksek dogal sayida (690) buy-stop ile long; piyasa her yeni daha yuksek dogal sayiya ulastiginda stop 10 sent yukseltilir, 10 sentlik geri cekilme pozisyondan cikarir.")

add("13596",yon="both",
 giris_long="Tunel: RH = max(high[t-20..t-1]), RL = min(low[t-20..t-1]); konsolidasyon kosulu ADX14[t-1] < 20. Sinyal: close[t] > RH.",
 giris_short="Ayni tunel ve ADX14[t-1] < 20; close[t] < RL.",
 stop=DS_B,hedef="long: entry + (RH - RL); short: entry - (RH - RL)",
 parametreler={"tunel_N":20,"ADX_esik":20},
 fable_ekleri=[ek("konsolidasyon/tunel","onceki 20 barin high/low'u yatay destek-direnc; ADX14 < 20","kitap gorsel tespit istiyor; standart yatay aralik + yaygin yanallik olcutu"),
  ek("stop","1.5*ATR14","kitap stop vermiyor; sahip varsayilani"),E_ATR],
 kitap_ozeti="Konsolidasyonu bul, yatay destek ve direnc ciz; fiyat cizgilerden birini kirip bar tunelin disinda kapandiginda kirilma yonunde gir; fiyatin tunel genisligi kadar gitmesi beklenir.")

add("13701",yon="short",
 giris_short=SW(5)+YTL+"Sinyal: close[t] < YTL(t) ve close[t-1] >= YTL(t-1). Giris sinyal bari kapanisinda (= sonraki mumun acilisi).",
 stop=DS_S,hedef="entry - 2*(stop - entry)",parametreler={"swing_N":5},
 fable_ekleri=[sw_ek(5),ek("trend cizgisi","son iki onayli swing dipten gecen yukselen dogru","kitap 'dusukler boyunca cizilir' diyor; iki noktali standart cizim"),ek("'dogrulanmis kirilma'","cizgi altinda bar kapanisi","standart teyit"),E_DEF,E_ATR],
 kitap_ozeti="Dusukler boyunca trend cizgisi cizilir; cizginin asagi dogrulanmis kirilmasinda bir sonraki mumun acilisinda (2.) satis islemi acilir.")

add("7551",yon="long",
 giris_long=SW(5)+DTL+"Kirilim bari b: close[b] > DTL(b) ve close[b-1] <= DTL(b-1). Yerel tepe p: b <= p, onayli SH(2) (high[p] > max(high[p-2..p-1]) ve high[p] > max(high[p+1..p+2])), b'den sonraki ilk boyle tepe. Sinyal: p onaylandiktan sonra (t >= p+2) ilk close[t] > high[p] ve close[t-1] <= high[p], t <= b+30.",
 stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"cizgi_swing_N":5,"yerel_tepe_N":2,"pencere":30},
 fable_ekleri=[sw_ek(5),ek("cizgi","son iki onayli swing tepeden gecen alcalan trend cizgisi, kapanisla kirilim","kitap cizimi tanimlamiyor"),ek("yerel tepe","2 barlik fraktal","'yerel' = kucuk swing"),ek("tepe kirilimi","tepe ustunde kapanis","emir tipi yok"),ek("gecerlilik","kirilimdan sonra 30 bar","sonlu pencere gerekli"),
  ek("yon","long","alinti 'yerel tepe' ve onun kirilmasini anlatiyor"),E_DEF,E_ATR],
 kitap_ozeti="Cizgi kirildiktan ve yerel bir tepe olustuktan sonra, bu tepenin kirilmasiyla giris yapmak da mumkundur.")

add("8566",yon="both",
 giris_long="Yalniz 15m. Europe/London saatine gore (yaz saati dahil): A = acilis saati 04:15 olan 15m barin kapanisi, B = acilis saati 08:15 olan 15m barin kapanisi. Sinyal bari t = 08:15 bari (08:30'da kapanir): B < A ise long.",
 giris_short="Ayni barlar: B > A ise short.",
 stop="long: entry - 3*ATR14[t]; short: entry + 3*ATR14[t] (15m ATR)",
 hedef=T2,filtre="zaman dilimi = 15m; gunde tek sinyal (08:30 Londra)",
 parametreler={"saat_A":"04:15 London","saat_B":"08:15 London","stop_ATR":3},
 fable_ekleri=[ek("30 pip stop","3*ATR14 (15m)","pip kriptoya tasinamaz; forex majorlerinde 15m ATR yaklasik 10 pip, 30 pip = 3 ATR"),
  ek("uc hedef (1R,2R,3R)","tek hedef 2R","format tek hedef istiyor; uc esit parcanin ortalamasi 2R"),
  ek("mum etiketi","mumlar acilis saatiyle etiketlenir; 08:15 mumu 08:30'da kapanir ve giris o anda yapilir","kitap 08:15 mumunun kapanisini karsilastirip 08:30'da giriyor"),
  ek("saat dilimi","Europe/London (GMT/BST)","kitap Londra saati diyor"),E_ATR],
 kitap_ozeti="Londra saatiyle 08:15 M15 mumunun kapanisi 04:15 kapanisindan dusukse 08:30'da al, yuksekse sat (ters yon); stop 30 pip, hedefler 30/60/90 pip.")

add("9409",yon="short",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_short=SW(2)+"m = en son onayli SL(2)'nin low'u. Sinyal (her bar kapanisinda): close[t] > m ise t+1 icin sell-stop verilir.",
 seviye_short="m - 1 tik",stop=DS_S,hedef="entry - 2*(stop - entry)",parametreler={"swing_N":2},
 fable_ekleri=[sw_ek(2,"'kucuk salinim' icin en kucuk standart fraktal"),ek("varyant","kucuk swing dibi kirilimi (bir-bar-dip takibi varyanti kodlanmadi)","alinti iki tetikleyici sayiyor; tek kural icin ilki"),ek("tik",TICK,""),
  ek("zaman dilimi","kitap 3 dakikalik; test dilimlerinde ayni kural","test plani"),E_DEF,E_ATR],
 kitap_ozeti="Giris tetikleyicilerinden biri, kucuk bir salinim dibinin altina dusus veya bir-bar-dip seviyesinin takibidir.")

add("10617",yon="both",giris_tipi="stop",emir_gecerlilik_bar=3,stil="sahte_kirilim",
 giris_short=RS5+"Boga kirilim mumu b: close[b] > R ve close[b-1] <= R ve close[b] > open[b]. Sinyal bari t = b; emir b kapaninca verilir.",
 giris_long="Ayi kirilim mumu b: close[b] < Sup ve close[b-1] >= Sup ve close[b] < open[b]. Sinyal bari t = b.",
 seviye_short="low[b] - 1 tik (sell-stop)",seviye_long="high[b] + 1 tik (buy-stop)",
 stop=DS_B,hedef=T2,parametreler={"swing_N":5},
 fable_ekleri=[sw_ek(5),ek("seviye","en son onayli swing tepe/dip","kitap alintisi seviyeyi tanimlamiyor"),ek("'seviyeden cikan mum'","seviye disinda kapanan ilk mum","standart"),
  ek("yon yorumu","kitabin ornegi aynen: short icin BOGA kirilim mumunun ALTINA sell-stop; long icin aynasi (ayi mumunun ustune buy-stop)","alintidaki tek acik ornek bu; ceviri hatasi ihtimali var (devam yonlu giris kastedilmis olabilir), sahip teyidi onerilir"),
  ek("emir omru","3 bar","kitap vermiyor"),ek("tik",TICK,""),E_DEF,E_ATR],
 kitap_ozeti="Seviyeden yeni cikan mumun ustune veya altina giris emri koy (ornek: short islem icin boga kirilma mumunun altina sell-stop).")

add("1294",yon="both",
 giris_long="6 sembol (BTC ETH SOL XRP BNB TRX) icin ayni zaman diliminde mom_i[t] = close_i[t-1]/close_i[t-12] - 1 (son bar haric son 12 bar). Semboller mom'a gore siralanir. Sinyal: sembol t'de ilk 2'de ve t-1'de ilk 2'de degil.",
 giris_short="Sembol t'de son 2'de ve t-1'de son 2'de degil.",
 stop="yok",hedef="yok",cikis="long: sembol ilk 2'den ciktiginda; short: sembol son 2'den ciktiginda (her bar yeniden siralama)",
 parametreler={"lookback":12,"atla":1,"ust_adet":2,"alt_adet":2},
 fable_ekleri=[ek("kac varlik","6 icinden en iyi 2 long, en kotu 2 short","kitap sayi vermiyor; ust/alt ucte bir standart momentum portfoyu"),ek("yeniden dengeleme","her bar","12 ay = 12 bar kriteriyle aylik = her bar"),
  ek("cikis","siralamadan dusunce","kesitsel momentumda pozisyonu siralama belirler; ATR stop/2R yerine"),ek("motor gereksinimi","coklu sembol (kesitsel) veri","kural dogasi geregi semboller arasi")],
 kitap_ozeti="Momentum, en son ay haric son on iki ayin getirisiyle olculur; en iyi performans gosterenlerde long, en kotulerde short.")

add("7605",yon="both",
 giris_long="close[t] > max(high[t-20..t-1]) ve volume[t] >= 1.5*SMA(volume,20)[t-1]",
 giris_short="close[t] < min(low[t-20..t-1]) ve volume[t] >= 1.5*SMA(volume,20)[t-1]",
 stop=DS_B,hedef=T2,parametreler={"aralik_N":20,"hacim_kati":1.5,"hacim_ort":20},
 fable_ekleri=[ek("tipik fiyat araligi","onceki 20 barin high/low'u","kitap tanimlamiyor; standart 20"),ek("hacim artisi","hacim >= 1.5 x 20 bar ortalamasi","yaygin hacim teyidi esigi"),ek("kirilim","kapanis","emir tipi yok"),E_DEF,E_ATR],
 kitap_ozeti="Breakout: fiyat tipik fiyat araliginin disina ciktiginda gir; basari icin hacimde de artis olmali.")

add("15437",yon="both",
 giris_long="Boga yutan: close[t-1] < open[t-1] ve close[t] > open[t] ve open[t] <= close[t-1] ve close[t] >= open[t-1] ve (close[t]-open[t]) > (open[t-1]-close[t-1]) ve min(low[t-1],low[t]) == min(low[t-4..t]).",
 giris_short="Ayi yutan: close[t-1] > open[t-1] ve close[t] < open[t] ve open[t] >= close[t-1] ve close[t] <= open[t-1] ve (open[t]-close[t]) > (close[t-1]-open[t-1]) ve max(high[t-1],high[t]) == max(high[t-4..t]).",
 stop=DS_B,hedef=T2,
 fable_ekleri=[ek("yutan mum tanimi","govde onceki ters renkli govdeyi tamamen kapsar ve daha buyuk","standart mum formasyonu tanimi"),ek("onceki hareket","formasyon son 5 barin dibinde (boga) / tepesinde (ayi)","yutan formasyon tanimi geregi bir dusus/yukselis sonunda olusmali"),
  ek("yon","boga yutan long, ayi yutan short","kitap yalniz formasyon adini veriyor; formasyon iki yonlu tanimlidir"),E_DEF,E_ATR],
 kitap_ozeti="Yutan desen, konsolidasyon kopusu tetikleyicisinin yakalayamadigi islemleri yakalayan bir giris tetikleyicisidir.")

add("16377",yon="long",
 giris_long=SW(5)+"R = en son onayli SH(5) high'i. Sinyal: close[t] > R ve close[t-1] <= R.",
 stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"swing_N":5},
 fable_ekleri=[sw_ek(5),ek("direnc","en son onayli swing tepe","kitap tanimlamiyor"),ek("'sicrama'","direnc ustunde kapanis","emir tipi yok"),E_DEF,E_ATR],
 kitap_ozeti="Direncin ustune bir sicrama olursa net bir alim sinyali olusur.")

add("6218",yon="long",
 giris_long="C1[t] = close[t] > SMA50[t] ('gunluk' yukari trend). C2[t] = close[t] > SMA150[t] ('haftalik' yukari trend: 30 haftalik ortalama = 150 bar). Sinyal: C1[t] ve C2[t] ve NOT(C1[t-1] ve C2[t-1]).",
 stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"SMA_kisa":50,"SMA_uzun":150},
 fable_ekleri=[ek("'gunluk yukari trend'","kapanis > SMA50","kitap alintisi olcut vermiyor; standart"),ek("'haftalik yukari trend'","kapanis > SMA150 (30 hafta x 5 bar)","30 haftalik ortalama haftalik trend icin klasik olcut; ayri zaman dilimi yerine ayni barlarda es deger periyot"),
  ek("giris ani","iki kosulun birlikte ilk saglandigi bar","durum kosulundan tek sinyal uretmek icin"),E_DEF,E_ATR],
 kitap_ozeti="Haftalik grafik de gunluk grafik de yukari trenddeyse hisse satin alinabilir (devam etmeden once biraz dusebilir).")

add("7549",yon="long",
 giris_long=SW(5)+"h1,h2,h3 = t aninda bilinen son uc onayli SH(5)'in high'lari; ucu de son 100 bar icinde. Kosul: max(h1,h2,h3) - min(h1,h2,h3) <= 0.5*ATR14[t] (ayni seviyeye uc dokunus). Lv = max(h1,h2,h3). Sinyal: close[t] > Lv ve close[t-1] <= Lv.",
 stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"swing_N":5,"kume_tolerans":"0.5*ATR14","lookback":100},
 fable_ekleri=[sw_ek(5),ek("seviye ve uc dokunus","ardisik son uc swing tepe birbirine 0.5*ATR14 mesafede","kitap 'seviye tekrar tekrar test edilir (uc dokunus)' diyor; dokunus = seviyede swing tepe"),
  ek("giris","ucuncu dokunustan sonra seviye ustunde kapanis","kitap konusu 'yerel zirvelerin kirilmasi'; hizlanma kirilimla baslar"),E_DEF,E_ATR],
 kitap_ozeti="Yerel zirvelerin kirilmasi: seviye uc kez test edilmisse yukselis genellikle ucuncu dokunustan sonra hizlanir.")

add("10328",yon="long",
 giris_long=RS5+"Ret mumu: low[t] <= Sup + 0.25*ATR14[t] ve close[t] > Sup ve (min(open[t],close[t]) - low[t]) >= 2*abs(close[t]-open[t]). Onceki hareket: SHp = Sup'u olusturan swing dipten onceki en son onayli SH(5) high'i; hedef_fiyat = Sup + 0.5*(SHp - Sup); kosul hedef_fiyat > close[t].",
 stop="min(low[t], Sup) - 1 tik",hedef="Sup + 0.5*(SHp - Sup) (onceki dusus hareketinin %50 geri alimi)",
 parametreler={"swing_N":5,"tolerans":"0.25*ATR14","fitil_govde_orani":2},
 fable_ekleri=[sw_ek(5),ek("destek","en son onayli swing dip","kitap cizgiyi gorsel veriyor"),ek("ret mumu","alt fitil >= 2 x govde ve destek ustunde kapanis","standart pin bar / ret tanimi"),ek("dokunma toleransi","0.25*ATR14",""),
  ek("hedef","onceki hareketin %50'si (ilk konsolidasyon bolgesi secenegi kodlanmadi)","kitap iki secenek veriyor; mekanik olan secildi"),ek("yon","long (destekten ret)","giris metni destegi tarif ediyor"),ek("tik",TICK,""),E_ATR],
 kitap_ozeti="Daha guvenli giris destekteki gercek ret (giris #2); stop destegin altina; en iyi kisa vadeli cikis ilk konsolidasyon bolgesi veya onceki hareketin %50 geri cekilmesi.")

add("14768",yon="long",giris_tipi="limit",emir_gecerlilik_bar=50,
 giris_long="Talep bolgesi: cikis mumu e: close[e] > open[e], (high[e]-low[e]) >= 1.5*ATR14[e-1], (close[e]-open[e]) >= 0.6*(high[e]-low[e]). Taban: e-1'den geriye dogru ardisik, abs(close-open) <= 0.5*(high-low) kosulunu saglayan barlar, en az 1 en cok 3 bar (e-k..e-1). close[e] > max(high[e-k..e-1]). proksimal = max(max(open,close)[e-k..e-1]); distal = min(low[e-k..e-1]). Sinyal bari t = e; emir e kapaninca verilir, ilk dolusta veya 50 bar sonunda biter; arada close < distal olursa iptal.",
 seviye_long="proksimal + 0.1*ATR14[e] (limit alis)",
 stop="distal - 0.1*ATR14[e]",hedef="entry + 2*(entry - stop)",
 parametreler={"cikis_mumu_aralik":"1.5*ATR14","cikis_govde_orani":0.6,"taban_max_bar":3,"taban_govde_orani":0.5,"tampon":"0.1*ATR14","bolge_omru":50},
 fable_ekleri=[ek("talep bolgesi tanimi","1-3 kucuk govdeli taban mumu + genis govdeli yukari cikis mumu","arz/talep yonteminin standart 'taban + patlayici cikis' tanimi; kitap alintisi yalniz proksimal/distal cizgileri aniyor"),
  ek("proksimal/distal","taban govdelerinin ustu / taban fitillerinin dibi","standart"),ek("'biraz ustu/alti' tamponu","0.1*ATR14",""),ek("bolge omru","50 bar, tek kullanim","taze bolge ilkesi"),ek("hedef","2R","kitap vermiyor; sahip varsayilani"),
  ek("zaman dilimi","kitap 5 dakikalik; test dilimlerinde ayni kural","test plani"),E_ATR],
 kitap_ozeti="Proksimal cizginin biraz ustunden giris, stop distal cizginin biraz altinda (talep bolgesine donus).")

add("15639",yon="long",
 giris_long=SW(3)+"L2 = en son onayli SL(3), L1 = ondan onceki onayli SL(3), H0 = L1'den onceki en son onayli SH(3). Kosul: low[L2] > low[L1] (daha yuksek dip). dusus = high[H0] - low[L1]; hedef_fiyat = low[L1] + 0.5*dusus. Sinyal: L2'nin onaylandigi bar (t = L2+3) ve close[t] < hedef_fiyat.",
 stop=DS_L,hedef="low[L1] + 0.5*(high[H0] - low[L1])",parametreler={"swing_N":3,"geri_alim":0.5},
 fable_ekleri=[sw_ek(3),ek("giris ani","daha yuksek dibin onaylandigi bar kapanisi","dip ancak sag taraf tamamlaninca bilinir"),ek("hedef","dususun %50 geri alimi (ust sinir)","kitap '%50'den az geri cekilme veya ilk kucuk direnc' diyor; mekanik olan ve sinir deger alindi"),
  ek("stop","1.5*ATR14","kitap vermiyor; sahip varsayilani"),ek("zaman dilimi","kitap 5 dakikalik; test dilimlerinde ayni kural","test plani"),E_ATR],
 kitap_ozeti="Agresif trader 5 dakikalik grafikte daha yuksek bir dibi satin alir; hedef dususun %50'sinden az bir geri alim veya ilk kucuk direnc alani.")

add("3748",yon="long",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long=SW(3)+"Zigzag: onayli SH(3)/SL(3) sirasi; ardisik ayni tur swinglerden daha uc olan tutulur. Son dort donus sirasiyla H0 (tepe), L0 (dip), H1 (tepe), L1 (dip, en son donus); Hm1 = H0'dan onceki zigzag tepesi. Kosullar: high[H0] < high[Hm1] (onceki yapi dusen tepe), high[H1] > high[H0] (ilk daha yuksek tepe), low[L1] > low[L0] (ilk daha yuksek dip). Sinyal (her bar kapanisinda, L1 en son donus oldugu surece): close[t] <= high[H1] ve min(low[L1..t]) >= low[L1] ise t+1 icin buy-stop.",
 seviye_long="high[H1] + 1 tik",
 stop="baslangic: low[L1] - 1 tik. Iz suren: giristen sonra onaylanan her yeni SL(3), bir onceki stop dibinden yuksekse stop = o dibin low'u - 1 tik.",
 hedef="yok",cikis="yok (yalniz iz suren stop)",parametreler={"swing_N":3},
 fable_ekleri=[sw_ek(3),ek("'ilk' daha yuksek tepe","onceki tepe dusen tepe olmali (high[H0] < high[Hm1])","kitap 'ilk daha yuksek tepe/dip formasyonu' diyor = dusus yapisindan sonraki ilk donus"),ek("giris emri","ilk yuksek tepenin 1 tik ustunde buy-stop","kitap 'seviye gecildiginde' diyor"),ek("tik",TICK,"")],
 kitap_ozeti="Ilk daha yuksek tepe - daha yuksek dip formasyonunda, duzeltmeden sonraki yukseliste ilk yuksek tepe seviyesi gecildiginde al; stop ilk yuksek dibin altinda, ardisik yuksek diplere tasinir.")

add("12957",yon="long",
 giris_long="iB = argmax(high[t-20..t-1]) (esitlikte en son), B = high[iB]; A = min(low[iB-20..iB]); P = min(low[iB+1..t]); r = (B - P)/(B - A). Sinyal: iB <= t-2 ve 0.382 <= r <= 0.50 ve close[t] > high[t-1].",
 stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"lookback":20,"r_min":0.382,"r_max":0.5},
 fable_ekleri=[ek("bacak olcumu","son 20 barin zirvesi B ve ondan onceki 20 barin dibi A","kitap olcumu tarif etmiyor; standart 20 barlik pencere"),ek("geri cekilme bandi","%38.2 - %50","kitap 'yaklasik %38 veya %50' diyor"),
  ek("'tersine donus' tetikleyicisi","onceki barin high'i ustunde kapanis","standart donus teyidi"),E_DEF,E_ATR],
 kitap_ozeti="Yeni yuksekten hemen almak yerine fiyatin yaklasik %38 veya %50 geri cekilmesini bekle, ardindan tersine donuste al.")

add("13657",yon="short",
 giris_short=SW(5)+"Bacak: Ls = en son onayli SL(5) low'u (bar iL), Hs = iL'den onceki en son onayli SH(5) high'i. F25 = Ls + 0.25*(Hs - Ls). Sinyal: high[t] < F25 ve high[t-1] >= F25 (mum golgeleriyle birlikte tamamen seviyenin altinda, ilk kez) ve t > iL.",
 filtre="EMA20[t] < SMA50[t] ve RSI14[t] < 50",
 stop=DS_S,hedef="entry - 2*(stop - entry)",parametreler={"swing_N":5,"fib":0.25,"EMA":20,"SMA":50,"RSI":14},
 fable_ekleri=[sw_ek(5),ek("fib bacagi","son onayli swing tepe -> swing dip dusus bacagi; 0.25 seviyesi dipten yukari olculur","kitap alintisi bacagi tanimlamiyor; short icin dusus bacaginin geri cekilmesi standart cizim"),
  ek("EMA/SMA periyotlari","EMA20 ve SMA50 (EMA altta = dusus trendi)","kitap periyot vermiyor; yaygin ikili"),ek("RSI","RSI14 < 50","kitap esigi 50 veriyor, periyot standart 14"),
  ek("zaman dilimi","kitap 3-4 saatlik; test dilimlerinde ayni kural","test plani"),E_DEF,E_ATR],
 kitap_ozeti="Golgeleri dahil tam bir mum 0.250 Fibonacci geri cekilme seviyesinin altinda kapanirsa short; EMA/SMA trendi ve RSI (50 alti yalniz satis) filtreleriyle.")

add("PA-SDR-06",yon="both",
 giris_long=SW(5)+YTL+"Kanal cizgisi KU(x) = YTL(x) + (high[m] - YTL(m)), m = argmax(high[a..b]) (iki dip arasindaki en yuksek tepeden paralel). Sinyal: abs(close[t] - YTL(t)) <= 0.2*ATR14[t] ve abs(close[t-1] - YTL(t-1)) > 0.2*ATR14[t-1].",
 giris_short=DTL+"Kanal cizgisi KA(x) = DTL(x) - (DTL(m) - low[m]), m = argmin(low[a..b]). Sinyal: abs(close[t] - DTL(t)) <= 0.2*ATR14[t] ve abs(close[t-1] - DTL(t-1)) > 0.2*ATR14[t-1].",
 stop="long: YTL(t) - 0.3*ATR14[t]; short: DTL(t) + 0.3*ATR14[t]",
 hedef="long: KU(x) (karsi kanal cizgisinin her bardaki degeri; high[x] >= KU(x) olunca cik); short: KA(x) (low[x] <= KA(x))",
 parametreler={"swing_N":5,"test_tolerans":"0.2*ATR14","stop_tampon":"0.3*ATR14"},
 fable_ekleri=[ek("varyant","MI varyanti: cizgi testinde trend yonunde giris (DA kirilim+onay filtresi kodlanmadi)","katalog iki kaynagi birlestiriyor; stop ve hedef MI'ye ait"),sw_ek(5),
  ek("'karsi uctan paralel'","iki swing arasindaki en uc noktadan gecen paralel","standart kanal cizimi"),ek("ilk test","onceki bar tolerans disinda (kenar tetikli)","cizgi yakininda her barda tekrar giris olmamasi icin"),E_ATR],
 kitap_ozeti="Yukselis: son 2 swing dipten trend cizgisi, karsi uctan paraleli kanal; cizgi testinde (|c-cizgi| <= 0.2 ATR) trend yonunde gir, stop cizginin 0.3 ATR otesi, hedef karsi kanal cizgisi (dusus icin ayna).")

add("PA-TRD-04",yon="both",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_long="Birikim: BH = max(high[t-9..t]), BL = min(low[t-9..t]); BH - BL <= 3*ATR14[t]. Trend yonu: SMA20[t] > SMA20[t-10]. MA filtresi: abs(SMA20[t] - BL) <= 0.5*ATR14[t]. Hepsi dogruysa t+1 icin buy-stop.",
 giris_short="Ayni birikim; SMA20[t] < SMA20[t-10]; abs(SMA20[t] - BH) <= 0.5*ATR14[t]; t+1 icin sell-stop.",
 seviye_long="BH + 1 tik",seviye_short="BL - 1 tik",
 stop="long: BL - 1.0*ATR14[t]; short: BH + 1.0*ATR14[t]",
 hedef="yok",cikis="3*ATR iz suren stop: long: max(high[giris..x]) - 3*ATR14[x] altinda kapanis/temas; short: min(low[giris..x]) + 3*ATR14[x]",
 parametreler={"M":10,"aralik_esik":"3*ATR14","MA":20,"MA_tolerans":"0.5*ATR14","iz_ATR":3},
 fable_ekleri=[ek("birikim tanimi","M = 10 bar, toplam aralik <= 3*ATR14","katalog iki secenek ve M 5-10 veriyor (kitapta tanim yok); tek secim"),ek("giris varyanti","birikim tepesi ustune buy-stop (kitap); on-kirilma/ret mumu varyanti kodlanmadi","katalogda kitap varyanti bu, on-kirilmanin netligi dusuk"),
  ek("trend yonu","SMA20'nin 10 barlik egimi","katalog 'trend yonlu kirilim' diyor, yon olcutu vermiyor; filtrede zaten MA20 kullaniliyor"),ek("short aynasi","MA20 ile birikim tepesi yakinligi","katalog yonu 'her ikisi'"),ek("tik",TICK,""),E_ATR],
 kitap_ozeti="Trend icinde birikim (dar aralik) sonrasi trend yonlu kirilim: birikim tepesi ustune buy-stop, stop birikim dibi - 1 ATR, MA20 birikim dibine yakin olmali, cikis 3 ATR iz suren stop.")

add("15180",yon="short",giris_tipi="stop",emir_gecerlilik_bar=1,
 giris_short=SW(3)+"Zigzag (ardisik ayni tur swinglerden uc olan tutulur). Son dort donus sirasiyla: P1 = SH (tepe 1), P2 = SL (nokta 2), P3 = SH (nokta 3), RH = SL (Ross Kancasi, en son donus). Kosullar: high[P3] < high[P1]; low[RH] < low[P2]. Sinyal (her bar kapanisinda, RH en son onayli donus oldugu surece): close[t] > low[RH] ve max(high[RH..t]) < high[P3] ise t+1 icin sell-stop.",
 seviye_short="low[RH] - 1 tik",stop=DS_S,hedef="entry - 2*(stop - entry)",parametreler={"swing_N":3},
 fable_ekleri=[sw_ek(3),ek("1-2-3 tepe ve Ross Kancasi","P3 < P1 (dusen tepe), kanca dibi P2'nin altinda","Ross 1-2-3 / kanca standart tanimi; kitap 'kanca nokta 2'ye gore daha dusuk' diyor"),ek("giris tetikleyicisi","toparlanma sonrasi kanca dibinin 1 tik alti sell-stop","Ross Kancasi icin standart giris"),ek("gecersizlik","toparlanma nokta 3'u asarsa","formasyon bozulur"),ek("tik",TICK,""),E_DEF,E_ATR],
 kitap_ozeti="1-2-3 tepe sonrasinda nokta 2'nin altinda olusan goreli minimum (Ross Kancasi) seviyesinden teknik toparlanma, trend takip mantigiyla yeni short firsati yaratir.")

add("3767",yon="long",
 giris_long=SW(5)+YTL+"Ilk kirilim bari b: close[b] < YTL(b) ve close[b-1] >= YTL(b-1); cizgi (a,b noktalari) b aninda dondurulur ve bu cizgi icin ilk kirilim olmali. Sinyal: b < t <= b+3 ve close[t] > YTL(t) (cizgi ustunde tekrar kapanis; ilk boyle bar).",
 stop="min(low[b..t]) - 1 tik",hedef="YTL(b) * 1.17 (kirilma noktasindan +%17)",
 parametreler={"swing_N":5,"geri_donus_bar":3,"hedef_yuzde":17},
 fable_ekleri=[sw_ek(5),ek("trend cizgisi","son iki onayli swing dipten gecen yukselen dogru, kirilim aninda dondurulur","kitap cizimi tarif etmiyor"),ek("'birkac gun'","en cok 3 bar","'birkac' icin en kucuk makul sayi"),
  ek("hedef","+%17 (kitabin %17-20 araliginin alt siniri, ilk ulasilan)","kitap aralik veriyor"),ek("tik",TICK,"")],
 kitap_ozeti="Yukselis trend cizgisinin ilk kirilmasi silkeleme sayilir; birkac gun icinde cizgi ustunde tekrar kapanista al, stop cizgi altinda yapilan son dusuklerin alti, kirilma noktasindan %17-20 yukseliste kar al.")

add("5831",yon="long",giris_tipi="limit",emir_gecerlilik_bar=1,
 giris_long=SW(5)+YTL+"Sinyal (her bar kapanisinda): close[t] > YTL(t+1) + 0.1*ATR14[t] ise t+1 icin limit alis verilir.",
 seviye_long="YTL(t+1) + 0.1*ATR14[t]",stop=DS_L,hedef="entry + 2*(entry - stop)",parametreler={"swing_N":5,"tampon":"0.1*ATR14"},
 fable_ekleri=[sw_ek(5),ek("trend cizgisi","son iki onayli swing dipten gecen yukselen dogru","kitap cizimi tarif etmiyor"),ek("'birkac pip once'","cizginin 0.1*ATR14 ustunde limit emir","pip karsiligi"),E_DEF,E_ATR],
 kitap_ozeti="Yukselis trendinde, fiyat trend cizgisine dokunmadan birkac pip once isleme gir.")

add("14580",yon="both",giris_tipi="limit",emir_gecerlilik_bar=1,
 giris_long=SW(5)+YTL+"Sinyal (her bar kapanisinda): close[t] > YTL(t+1) + 0.1*ATR14[t] ise t+1 icin limit alis.",
 giris_short=DTL+"close[t] < DTL(t+1) - 0.1*ATR14[t] ise t+1 icin limit satis.",
 seviye_long="YTL(t+1) + 0.1*ATR14[t]",seviye_short="DTL(t+1) - 0.1*ATR14[t]",
 stop="long: entry - 1.0*ATR14[t]; short: entry + 1.0*ATR14[t]",hedef=T2,parametreler={"swing_N":5,"tolerans":"0.1*ATR14","stop_ATR":1.0},
 fable_ekleri=[sw_ek(5),ek("trend cizgisi","son iki onayli swingden gecen dogru (yukselen cizgide long, alcalan cizgide short)","kitap cizimi alintida yok; yon cizginin egiminden gelir"),ek("'neredeyse dokunma'","cizgiye 0.1*ATR14 kala limit emir",""),
  ek("10-30 pip stop","1.0*ATR14 (girişten)","pip kriptoya tasinamaz; 20 pip ortalamasi forex majorlerinde yaklasik 1 saatlik ATR"),ek("hedef","2R","kitap 'yukaridaki kurallara benzer' diyor, alintida yok; sahip varsayilani"),E_ATR],
 kitap_ozeti="Agresif giris: trend cizgisine dokunuldugunda veya neredeyse dokunuldugunda hemen gir; stop giristen 10-30 pip uzakta.")

keys=["kural_no","kod","kitap","sayfa","stil","kodlanabilir","neden_kodlanamaz","yon","giris_tipi","emir_gecerlilik_bar","giris_long","giris_short","seviye_long","seviye_short","stop","hedef","cikis","filtre","parametreler","fable_ekleri","kitap_ozeti"]
out=[]
for r in inp:
    no=r["kural_no"]; d=S[no]
    d["kural_no"]=no; d["kod"]="PA_"+no; d["kitap"]=r["kitap_adi"]; d["sayfa"]=r["sayfa"]
    if not d["stil"]: d["stil"]=r["stil"]
    if d["giris_tipi"]=="kapanis": d["emir_gecerlilik_bar"]=0
    d["fable_ekleri"]=[e for e in d["fable_ekleri"]]
    out.append(json.dumps({k:d[k] for k in keys},ensure_ascii=False))
assert len(S)==len(inp)==len(set(r["kural_no"] for r in inp))
open(D+'spec/parti2.jsonl','w',encoding='utf-8').write("\n".join(out)+"\n")
