# Fable Advisor Denetimi: İşleyiş ve Strateji Tasarımı (5 Aralık 2026)

Kapsam: kod ve config okundu, hiçbir şey çalıştırılmadı ya da backtest edilmedi. Yollar `trader/` altında. Ekip lideri iki bulguyu kodda doğruladı: madde 7'deki `LiveRiskConfig` devralma sorunu ve madde 6'daki `walkforward.py`'nin çağrılmaması.

**Düzeltme:** evren ile engine `pairs` uyumlu. paper ve live config'leri aynı 107 çifti taşıyor.

## 1. Strateji yönelimi
- **Durum:** Kayıtlı tek strateji `bos` ("boş"), `signal=False` döner (`trader_core/signals.py:239-241`). `strategies/arms` paketi yok; `scan.py:43-44` ImportError'ı yutup boş aday tablosu üretir.
- **Zayıflık:** Altyapı hazır ama aday yok. `groups.py` hâlâ 42 kurulum/18 grup varsayıyor. `MultiArmSignalSource` (`strategy_runner.py:312`) olmayan bir stratejiye atıf yapıyor. v1b dersi: brüt +269 R, masraf 873 R. 3.078 kitap kuralı çoklu deneme (aşırı uyum) riskini büyütür.
- **Öneri:** Tek, önceden kayda alınmış aday (4s tetik) ve CANLI-K1 ölçütü. Kitap kurallarından toplu kol üretmeyin: en çok 3-5 fikir ailesi, deneme defterine yazılsın, DSR deneme sayısı buna göre artsın.

## 2. İzlenen çiftler
- **Durum:** 50 kripto + 50 hisse tokeni + 7 emtia. Hisse ve emtia kayması sabit tabloyla (4/6/8 bps).
- **Zayıflık:** Likidite/hacim eşiği bulunamadı (doğrulanmadı); seçim piyasa değeri sırasına dayanıyor. `universe.py` varsayılanı 20/20, json 50/50. Korelasyon freni kaldırılmış; küme tavanı %20, hesap geneliyle aynı olduğu için bağlayıcı değil. 43→107 genişlemesinin likidite kanıtı yok.
- **Öneri:** 30 günlük medyan hacim ve spread eşiği koyun, hisse tokenlerinde seans dışı girişi kapatın, küme tavanını %8-10'a indirin, 20-30 likit çiftle başlayın.

## 3. Rejim tespiti
- **Durum:** 4s mumda sıralı kural: volatile → range → trend → unclear (`regime.py:217-233`). Histerezis yok.
- **Zayıflık:** Eşikler doğrulanmamış sabitler. Sınırda etiket çırpınır ve `regime_flip` çıkışını tetikler. Rejim bilgisi geçmişte en çok +0,04 R katkı sağladı.
- **Öneri:** Rejimi kapı olarak değil ML özelliği olarak kullanın; rejim çıkışına 2 ardışık 4s mum teyidi ekleyin.

## 4. Zaman dilimleri
- **Durum:** `bos` 1h tetik ve 4h rejim tanımlar; altyapı 1h/4h/1d girişi ve 15m karar adımını destekler.
- **Zayıflık:** "1g ATR" kullanımı doğrulanmadı; stop tetik zaman dilimindeki ATR'ye dayanıyor. 1h tetikte R başına maliyet v1b'yi batıran etkendi.
- **Öneri:** Varsayılan tetiği 4s yapın; 1h'yi yalnız maliyet/R testini geçen kurulumlara açın.

## 5. ML1 kapısı
- **Durum:** 200 işleme dek filtre yok; sonra eşik 0,50. Bantlar 0,5→%0,5 / 0,6→%1 / 0,7→%1,5. Kalibrasyon tutmazsa düz risk (`gates.py:97-112`). `ml1` bloğu live config'te yok.
- **Zayıflık:** 0,50 eşiği taban kazanma oranından ve R dağılımından bağımsız. 1,5 kat risk bandı küçük örneklemde tehlikeli. Aday yokken 200 işleme ulaşılamaz.
- **Öneri:** Eşiği beklenen R > 0 üzerinden seçin. Bantlar yalnız riski azaltsın, tavan hedef risk olsun ("ML yalnız çıkarır" ilkesi).

## 6. ML1 eğitimi
- **Durum:** Üç ayrı hat var:
  - `trader_ml/walkforward.py` (240/60/72/24): hiçbir modül çağırmıyor, **ölü**.
  - `ml1/train.py`: `table.py:24` çıkış sütunlarını null yazdığı için etiket üretilemiyor, fiilen ölü.
  - Canlı yol `trader_engine/ml1_ogren.py`: ridge 50, 30 gün yarı ömür, 4 dilimli sınama, AUC çıtası.
- **Zayıflık:** 63 özellik 200 işlemle eğitiliyor; ağırlıklar etkin örneklemi daha da düşürüyor. `r_net>0` etiketi büyüklüğü atıyor; kısmi kâr ve başa baş, kazanma oranını şişiriyor ama beklentiyi yansıtmıyor. Gölge etiketler kaba. `KILIT_ACIK=True` ile bağımsız sınav hakkı kaybedilmiş. Sızıntı koruması ise sağlam.
- **Öneri:** 10-15 özellik, en az 500 gerçek işlem. Etiket olarak R regresyonu ya da `r_net > maliyet payı`. Bugünden ileri kâğıt verisi yeni kilitli dönem olsun. Ölü hatlar silinsin ya da tek hatta birleştirilsin.

## 7. Boyutlandırma ve risk
- **Durum:** Risk %1, kaldıraç 3x, açık risk %20, 50 pozisyon. HARD (günlük %5), PAPER (%20), LIVE (günlük %8) (`risk.py:17-50`).
- **Zayıflık (doğrulandı):** `LiveRiskConfig`, `PaperRiskConfig`'ten türüyor (`risk.py:154`) ve `_DAILY_INCLUDES_OPEN_RISK=False` ayarını devralıyor (`risk.py:151`). Canlıda %8 günlük limit yalnız gerçekleşmiş zararı sayıyor; %20 açık riskle tek günde yaklaşık %28 kayıp mümkün. `max_positions: 50` "tavan kaldırıldı" notuyla çelişiyor. base risk 0,005, paper/live 0,01.
- **Öneri:** Canlıda açık risk günlük bütçeye dahil edilsin, açık risk %6-8'e çekilsin, kanıt gelene dek işlem riski %0,5 olsun.

## 8. Çıkışlar
- **Durum:** Başa baş +1R'de, kısmi kâr +1,5R'de %50, iz süren stop +1R'de (ATR×3). Zaman stopu (48 mum) yalnız hedef kipinde, rejim dönüşü yalnız iz süren kipte.
- **Zayıflık:** Başa baş ve iz süren stop aynı anda devreye giriyor; sıkı olan başa baş, 3 ATR'lik nefes payını fiilen iptal ediyor ve trend kuyruğunu kesiyor (v1b kazancı 12 saatten uzun işlemlerden geliyordu). `_EXIT_REGISTRY` boş, kayıtsız kurulumlar zorla kapanır.
- **Öneri:** Başa başı +1,5R'ye ya da kısmi kâr sonrasına taşıyın, ya da iz süren kipte kapatın. Kararı çıkış karşı-olgu verisiyle verin.

## 9. Mükerrerlikler
- Üç ML eğitim hattı; `ml1_ogren.py` sabitleri ile config kopyaları
- `KILIT_ACIK` üç modülde ayrı ayrı tanımlı
- `clusters` (5 küme) ile `kume_risk` (3 küme) aynı çiftleri iki kez tanımlıyor
- `target_trade_risk` iki yerde
- `_FILTERED_SKIPS` üç dosyada
- Kaldırılan ders sisteminin LESSON parametreleri `bos.py`'de duruyor
- Etiket ufku 72 mum, zaman stopu 48 mum: tutarsız
- Stratejisiz çalışan izleyiciler: `drift_monitor`, `vol_tahmin`, `risk_ladder`

## 10. En kritik 5 öneri (etki / çaba)
1. **Canlı risk ayarlarını düzeltin.** Açık risk günlük bütçeye girsin. Yüksek etki, yarım gün.
2. **Tek önceden kayda alınmış aday (4s) ve ileri dönem kilidi.** Toplu kol üretimini durdurun. En yüksek etki, 1-2 hafta.
3. **ML1'i küçültün.** 10-15 özellik, en az 500 işlem, bantlar yalnız riski azaltsın, eşik beklenen R üzerinden seçilsin. Yüksek etki, 2-3 gün.
4. **Evreni likidite eşiğiyle 20-30 çifte indirin.** Küme tavanı bağlayıcı olsun. Orta etki, 1 gün.
5. **Ölü katmanları temizleyin ve başa baş/iz süren çakışmasını çözün.** Orta etki, 2 gün.
