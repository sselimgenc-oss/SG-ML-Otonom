# B sınıfı kavramların mekanik tanımları

Kod: `ortak_b.py` (bu dosyayı izler). Test: `test_ortak_b.py`. Parametreler `VARSAYILAN` (V) içindedir; kartta değer varsa kart, yoksa V.
Bu dosya yalnız TANIM verir; hiçbir tanım için başarı/kârlılık iddiası yoktur. Sayısal eşikler kaynakların
verdiği değerlerdir; kaynak sayı vermiyorsa "seçim" diye işaretlenmiştir (veriye bakılarak ayarlanmamıştır).

Ortak ilkeler
- **Nedensellik:** her çıktı yalnız geçmiş + şimdiki barı kullanır. Pivot, oluştuğu bardan `pivot_n` bar SONRA bilinir; pivot kullanan her kavram bu gecikmeyi taşır.
- **Ölçek:** mesafe/tolerans ATR(14) katıdır (her varlık ve zaman diliminde aynı anlam).
- **Kırılım = kapanış.** Fitille aşma kırılım değildir (Murphy: kapanış filtresi).
- **Yön:** +1 boğa, -1 ayı, 0 yok. Ayı tanımı boğa tanımının fiyat ekseninde aynasıdır.

## 1. Yapı
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Pivot / swing tepe-dip | İki yanındaki n bardan yüksek (düşük) bar; n bar sonra onaylanır | pivot_n=5 | Bill Williams fraktalı, Murphy "reaction high/low"; n seçim |
| Zigzag (salınım dizisi) | Onaylı pivotların tepe-dip-tepe sırasına indirgenmesi; art arda aynı türde daha uç olan kalır | zigzag_k=6 | Yüzde/pivot zigzag'ın standart kuruluşu |
| Swing yapısı / trend | Son 2 tepe ve son 2 dip: ikisi de yükseliyorsa +1, ikisi de alçalıyorsa -1, yoksa 0 | – | Dow Teorisi (Murphy, Edwards&Magee) |
| Eşit tepe/dip | Son iki pivot arası fark ≤ 0.25 ATR | esit_tol_atr | ICT "equal highs/lows"; tolerans seçim |
| BOS | Kapanışın son onaylı pivot tepeyi (dibi) aşması, önceki kırılımla aynı yönde | – | Dow trend devamı; SMC adlandırması |
| CHoCH | Aynı kırılım, önceki kırılımın TERS yönünde ilk kez | – | Dow trend dönüşü (önceki dibin kırılması) |
| 1-2-3 dönüşü | Tepe – dip – daha düşük tepe, sonra kapanış dibin altında (aynası boğa) | formasyon_bekleme=20 | Sperandeo 1-2-3 |
| Likidite süpürmesi / stop avı / 2B | Bar son pivot dibin altına iner, üstünde kapanır (+1); tepe için aynası (-1) | – | Sperandeo 2B, Wyckoff spring, ICT sweep |
| Rejim | Kapanış > SMA200 ve SMA50 > SMA200: boğa; tersi ayı; diğer 0 | 50/200 | Murphy uzun vade trend filtresi |
| Güçlü trend | ADX ≥ 25; yön +DI/-DI | adx_esik=25 | Wilder |
| Geri çekilme (trend içi) | EMA20 > EMA50 iken bar EMA20'ye değer, EMA50 üstünde kapanır; Fibonacci'lisi §3 | 20/50 | Elder "değer bölgesi", Murphy |

## 2. Seviyeler
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Destek/direnç seviyesi | Son 250 barın onaylı pivotları (tepe+dip birlikte) fiyatça kümelenir; küme genişliği ≤ 0.5 ATR, ≥ 2 pivot; seviye = küme ortalaması. Destek = kapanışın altındaki en yakın, direnç = üstündeki en yakın | sr_bakis, sr_tol_atr, sr_min_dokunus | Murphy/E&M: seviye önceki tepki tepe-diplerinden oluşur, dokunuş arttıkça önem artar; sayılar seçim |
| "Güçlü/önemli" seviye | Aynı tanım, `*_dokunus` ≥ 3 | – | Murphy (test sayısı) |
| S/R bölgesi, "seviyeye yakın" | Seviye ± 0.5 ATR; bar bu banda değiyorsa yakın | yakin_atr | Seviye çizgi değil bölgedir (Murphy); genişlik seçim |
| Rol değişimi | Ek kural yok: kırılan direnç, tanım gereği kapanışın altında kalır ve "destek" olur | – | Murphy rol değişimi ilkesi |
| Yuvarlak sayı | Adım = fiyatın büyüklük basamağının onda biri (67 000→1 000; 2 400→100) | adım verilebilir | Psikolojik seviyeler (Murphy); adım seçim |
| Önceki gün/hafta H-L-C, pivot noktaları | Önceki tamamlanmış periyot; P=(H+L+C)/3, R1=2P−L, S1=2P−H, R2=P+(H−L), S2=P−(H−L) | periyot | Klasik floor pivot formülü |
| Seans / açılış aralığı | UTC saat penceresinin yüksek-düşüğü, pencere bitince bilinir. Asya 0–8, Londra 8–16, NY 13–21; açılış aralığı ilk saat | bas, bit | Crabel açılış aralığı; saatler yaygın kabul, seçim |
| Hacim profili: POC, VAH/VAL | Son 50 bar, 24 fiyat dilimi; POC = en hacimli dilim; değer alanı = POC'tan genişleyen %70 | profil_n, profil_kova | Steidlmayer/Dalton (%70 değer alanı). OHLCV yaklaşık: bar hacmi tipik fiyata yazılır |
| Üst zaman dilimi | Üst periyoda toplanır; yalnız TAMAMLANMIŞ üst barın değeri kullanılır | periyot | Elder üçlü ekran |

## 3. Çizgiler ve Fibonacci
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Trend çizgisi | Yükselen: son iki onaylı dipten geçen çizgi (eğim > 0). Düşen: son iki onaylı tepeden (eğim < 0) | pivot_n | Murphy/E&M: iki tepki noktası çizer (üçüncü dokunuş teyittir) |
| Kanal | Ana trend çizgisi + karşı taraftaki son pivottan geçen paralel. Eğim ≤ 0.03 ATR/bar ise kanal yok (bkz. range) | duz_egim | Murphy kanal çizgisi |
| Andrews çatalı | Son üç salınım A,B,C: orta çizgi A→BC orta noktası; paraleller B ve C'den | – | Andrews |
| Fibonacci geri çekilme | Son onaylı zigzag bacağı (p2→p1) üzerinde 23.6/38.2/50/61.8/78.6 | fib_geri | Murphy, Fischer |
| Fibonacci uzantı | Bacak başından 127.2 / 161.8 | fib_uzanti | aynı |
| OTE; premium/discount | Geri çekilme oranı 0.618–0.786; oran > 0.5 (yukarı bacakta) = discount | ote | ICT (62–79) |
| Fibonacci yelpazesi / hız çizgileri | Bacak başından, bacak ucunun dikeyindeki 38.2/50/61.8 noktalarına | – | Murphy |
| PLdot | Son 3 barın (H+L+C)/3 ortalaması | – | Drummond |

## 4. Kırılım ailesi
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Kırılım | Kapanış, önceki barda bilinen seviyeyi aşar; önceki kapanış aşmamıştı | tampon_atr=0 | Murphy kapanış filtresi |
| Hacim teyidi | Hacim > 1.5 × önceki 20 bar ortalaması | hacim_kat, hacim_n | E&M, Bulkowski |
| Sahte kırılım / tuzak | Kapanışla kırılan seviye en geç 3 barda kapanışla geri alınır | sahte_k=3 | Bulkowski "busted breakout", Sperandeo 2B, Turtle Soup; süre seçim |
| Retest | Kırılımdan sonra 20 bar içinde bar seviyenin 0.5 ATR yakınına döner ve kırılım tarafında kapanır | retest_bakis, yakin_atr | E&M/Bulkowski throwback-pullback |
| Range kırılımı | `range.aktif & close > ust` (veya `< alt`) | §6 | Darvas kutusu |

## 5. Mum ve bölge kavramları
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| İtki (dürtü/momentum) mumu | Aralık ≥ 1.5 × önceki ATR ve gövde ≥ aralığın %60'ı | itki_atr, itki_govde | "Geniş aralıklı bar" (Crabel, Elder); eşik seçim |
| Pin bar / fitil reddi | Bir fitil aralığın ≥ 2/3'ü | – | Pring "Pinocchio bar"; çekiç/kayan yıldız ortak.py'de |
| Boşluk (gap) | Açılış önceki barın yükseğinin üstünde / düşüğünün altında | – | E&M |
| FVG / dengesizlik | Boğa: low[t] > high[t−2]; bölge [high[t−2], low[t]]; kapanış öte yanına geçince biter | – | ICT üç mum tanımı |
| Order block | Yukarı yapı kırılımından önceki son düşüş mumu (≤ 10 bar geride); bölge = mumun [low, high]'ı; kapanış altına inince geçersiz | ob_bakis | ICT/SMC en yaygın tanım; bakış seçim |
| Breaker / mitigation | Ayrı tanım yok: geçersizleşen order block'a karşı yönden `retest` | – | ICT |
| Arz/talep bölgesi | Dar baz (3 bar, toplam yükseklik ≤ 1.5 ATR) + itki mumu; bölge = bazın [düşük, yüksek]'i (yükseliş: talep, düşüş: arz) | baz_n, baz_atr | Seiden "rally-base-rally / drop-base-rally"; sayılar seçim |

## 6. Yatay piyasa
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Range / konsolidasyon / kutu / dikdörtgen | Önceki 20 barın kutusu ≤ 5 ATR yüksekliğinde VE ADX < 25 | range_n, range_atr, range_adx | Wilder (ADX düşük = trendsiz), Darvas, E&M dikdörtgen; 5 ATR seçim |
| Range kenarı | Range aktifken bar kutu sınırının 0.5 ATR yakınında | yakin_atr | – |
| Sıkışma | Bollinger(20,2) bantları Keltner(20, 1.5 ATR) içinde | sikisma_kc_k | Carter "TTM Squeeze" (Bollinger bant daralması). NR7: ortak.nr |
| Birikim / dağıtım | Range aktif + öncesindeki 50 barda düşüş + range boyunca OBV artıyor = birikim; aynası dağıtım | birikim_onceki_n | Wyckoff (sadeleştirilmiş), Granville OBV |
| Spring / upthrust | Range kenarının dışına iğne, içeride kapanış | – | Wyckoff |

## 7. Devam formasyonları
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Bayrak / flama | Direk: 10 barda ≥ 4 ATR hareket. Konsolidasyon 5–15 bar, direğin ≤ %50'sini geri alır, hacmi direkten düşük. Sinyal: kapanışın konsolidasyon ucunu aşması. Bayrak-flama ayrımı yapılmaz | direk_n, direk_atr, bayrak_min/max, bayrak_geri | E&M, Bulkowski (kısa süre, azalan hacim, sert direk); sayılar seçim |
| Üçgen | Son 2 tepe + 2 dip zamanca iç içe, çizgiler yaklaşıyor. Simetrik: üst düşer, alt yükselir. Yükselen: üst yatay. Alçalan: alt yatay. Yatay = |eğim| ≤ 0.03 ATR/bar | duz_egim | E&M (en az 4 dönüş noktası) |
| Kama | İki çizgi aynı yöne eğimli ve yaklaşıyor; yükselen kama ayı, düşen kama boğa eğilimli | duz_egim | E&M, Bulkowski |
| Kulplu fincan | 60 barlık U (dip orta üçte birde; derinlik ≥ 5 ATR ve ≤ %50; sağ kenar ≈ sol kenar) + 10 barlık kulp fincanın üst yarısında. Sinyal: kapanış kulp tepesinin üstünde | fincan_n, kulp_n, fincan_derinlik_atr | O'Neil (kulp üst yarıda, alım noktası kulp tepesi). O'Neil'in %12–33 derinliği ve 7+ hafta süresi hisse/günlük içindir; ATR ve bar sayısına çevrildi (seçim) |
| Yuvarlak dip | Kulpsuz aynı U, taban dilimi sığ (≤ derinliğin %60'ı); sinyal: kapanış sol kenarın üstünde | fincan_n | E&M, Bulkowski "rounding bottom" |

## 8. Dönüş formasyonları
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Çift tepe/dip | Zigzag'ın son iki tepesi ≤ 0.5 ATR farkla, ≥ 10 bar arayla; aradaki dip ≥ 2 ATR aşağıda. Formasyon ancak kapanış boynu (aradaki dibi) kırınca tamamdır | cift_tol_atr, cift_min_bar, cift_derinlik_atr | E&M, Bulkowski (boyun kırılmadan çift tepe yoktur) |
| Üçlü tepe/dip | Aynı tanım, üç tepe (`adet=3`); boyun = iki dibin düşüğü | aynı | E&M |
| Baş-omuz / ters baş-omuz | Zigzag omuz-dip-baş-dip-omuz; baş iki omuzdan yüksek; omuzlar arası ve iki dip arası fark ≤ yüksekliğin %30'u; boyun = iki dipten geçen çizgi; sinyal = kapanışın boynu kırması | omuz_tol | E&M, Bulkowski; %30 seçim |
| Uyumsuzluk | Son iki onaylı pivot dip (≤ 60 bar arayla): fiyat düşük dip + osilatör yüksek dip = boğa. Gizli: fiyat yüksek dip + osilatör düşük dip. Tepelerde aynası. RSI(14) veya MACD çizgisi | div_max_bar | Murphy, Wilder (RSI), Elder; gizli: Cardwell |

## 9. Harmonik ve Elliott
| Kavram | Mekanik tanım | Parametre | Dayanak |
|---|---|---|---|
| Gartley / Yarasa / Kelebek / Yengeç | X,A,B,C,D = zigzag'ın son 5 noktası. b=AB/XA, c=BC/AB, d=AD/XA. Gartley b=.618, d=.786; Yarasa b=.382–.50, d=.886; Kelebek b=.786, d=1.27–1.618; Yengeç b=.382–.618, d=1.618; hepsinde c=.382–.886. D onaylandığında işaretlenir | harmonik_tol=%8 (göreli) | Carney; tolerans seçim |
| AB=CD | C, AB'nin .382–.886'sı; CD = AB (± tolerans) | aynı | Gartley / Carney |
| Elliott itki (5 dalga) | Zigzag'ın son 6 noktası; üç değişmez kural: 2. dalga 1'in başını geçmez; 3. dalga en kısa değildir; 4. dalga 1'in alanına girmez | – | Frost & Prechter |
| Elliott 3. dalga başlangıcı | 0-1-2 kurulu (2, 1'in %38.2–78.6'sını geri almış) ve kapanış 1. dalga tepesini aşar | – | Frost & Prechter |

## 10. Hedef
| Kavram | Mekanik tanım | Dayanak |
|---|---|---|
| Ölçülen hareket | Kırılım seviyesi ± formasyon yüksekliği (range/üçgen: taban; bayrak: direk; çift tepe, baş-omuz: tepe−boyun; fincan: derinlik; AB=CD: C ± AB) | E&M, Bulkowski |

## Tanımlanamayanlar
| Kavram | Neden |
|---|---|
| Tam Elliott sayımı (derece iç içeliği, düzeltme türleri, dalga etiketleme, alternasyon) | Aynı fiyat dizisi için birden çok geçerli sayım vardır; yalnız üç değişmez kural mekaniktir. Bu yüzden sadece tek dereceli itki ve 3. dalga başlangıcı tanımlandı |
| Gann açıları / fan / kare | 1×1 açısı fiyat-zaman ölçeği seçimine bağlıdır; evrensel bir ölçek yok |
| Gerçek likidite, emir defteri, stop kümeleri, hacim deltası, TPO | OHLCV'de yok. Likidite pivot ötesi olarak, profil tipik fiyatla yaklaşıklandı |
| Haber/temel, korelasyon, piyasalar arası analiz | Tek enstrümanın OHLCV'si dışında veri ister |
| "Kitabın tanımladığı…" diye atıf yapıp tanımı vermeyen kartlar (zarf, vektör vb.) | Kaynak tanım yok; kavram yukarıdaki tabloda varsa o kullanılır, yoksa kart kodlanamaz |
| Sezgisel nitelemeler ("temiz", "güzel", "net" formasyon) | Ölçüt yok; yukarıdaki eşikler dışında ek süzgeç uygulanmaz |
