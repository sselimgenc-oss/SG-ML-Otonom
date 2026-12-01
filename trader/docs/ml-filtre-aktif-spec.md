> **[24 Kasım 2026 — kod SİLİNDİ]** Kullanıcı kararıyla üç ML giriş filtresinin (v1 = r01, v2 = r02/r03, kurulum filtresi) kodu, testleri ve `ml_mode`/`ml_model_path`/`ml_features`/`ml_experimental`/`ml_pairs` yapılandırma anahtarları kod tabanından kaldırıldı. Bu belge yalnız geçmiş kaydıdır; geri açmak için kod yeniden yazılmalıdır (git geçmişi: silme işleminden önceki commit).
> **[24 Kasım 2026 — kullanıcı kararı: KAPALI]** Kâğıt ve canlıda `ml_mode: "off"`; gece eğitimi yapılmaz. Aşağıdaki metin geri açılış için kayıttır (bazı ayrıntılar eski: kod aile bazlı çalışır, eğitim 03:10 UTC).

# ML filtresi kâğıtta aktif (19.11 kullanıcı kararı)

**Karar:** `config/engine.paper.json` `ml_mode: "active"`. Kâğıt giriş kapısı (`gates.EntryGate.decide`, yalnız `mode=paper`), kurulum (arm_id, örn. `T1@1h`) için geçerli bir paket varsa girişi puanlar; puan `esik` altındaysa girişi `ml_filter` nedeniyle atlar. Karar satırı `final_action=skipped, skip_reason=ml_filter, ml_score=<puan>` olarak deftere yazılır; karşı-olgu kaydı mevcut atlama yolundan oluşur (alınmayan sinyal).

**Sınır:** Filtre yalnız bir YENİ girişe "hayır" diyebilir. Kapı, risk kontrolünden (`risk.check_entry`) ÖNCE yalnız atlar; boyut, kaldıraç, stop/hedef, günlük %5, kaldıraç 3-5x, küme/pozisyon tavanları ve risk kademesi filtreden etkilenmez. Yeni işlem açtıramaz.

**Serbest (filtre yok) durumları** (`ml_no_model` YAZILMAZ; yalnız log/özet): paket yok; hash/sürüm bozuk; `son_kullanma` geçmiş (21 gün); `n_egitim < 10`; `ortak_ogrenme` ya da numpy yüklenemedi; puanlama istisnası; `TRADER_OGRENME_FILTRE_KAPALI=1`. Filtre hatası motoru durdurmaz.

**Bileşenler:**
- `src/trader_engine/ogrenme_filtre.py`: `FiltreDeposu` (paket önbelleği, `karar`), `ozellikler` (giriş ve eğitim aynı işlev: `trader_core.ml_live_v2.setup_feature_dict`), `adaylar_defterden`, `egit_hepsi`.
- Paket: `paket/ortak_ogrenme/filtre.py` (1.2.1; değiştirilmez). Dosya: `<defter dizini>/models/ortak_filtre/<arm>.json` (+ `.prev.json`).
- Eğitim: gece birimi `scripts/ml_retrain_run.py` (00:40 UTC), kurulum başına ≥10 kapanmış işlem; son eğitimden ≥10 yeni kapanan işlem ya da ≥20 gün geçtiyse yeniden eğitim (1L3A ile aynı eşikler). Satır = defterdeki kapanmış kâğıt işlemi; holdout (2026-05-01..2026-11-01) ile kesişen satır eğitimden düşer (`kilit_dusen`).
- Motor ortamı: `deploy/trader-engine@.service` PYTHONPATH `paket` dizinini içerir.
- Görünürlük: `status.json` `ml_filtre` {aktif_kurulum, atladi, gecti}; günlük özet `ogrenme.filtre_aktif` ve not "ML filtresi: N kurulumda aktif, bugün K giriş atlandı".

**Eski yol:** `ml_model_path` boş + `ml_pairs` yoksa eski tek-model (r03) yolu kapalı kalır (sağlık alarmı üretmez); ML etkinliği kurulum filtresindedir. Canlı/testnet yolu değişmedi.

**İlk etki:** bir kurulum ≥10 kapanmış işleme ulaştıktan sonraki ilk gece eğitiminde (00:40 UTC) paket oluşur; motor dosyayı bir sonraki girişte okur. Mevcut ML kurulum süzgeci (`trader_ml.setup_filter`, `var/learner/models/setup_filter`) gece eğitimine devam eder; motor tarafından tüketilmez.


## Bilinen riskler (26.11 sahip kararları, Paket 2)

- **Seçilim yanlılığı (karar #11):** model yalnız kendi geçirdiği işlemleri görür; rastgele geçiş payı bilerek yoktur.
- **Örneklem-dışı sınama (karar #1):** her yayın denemesinde (ilk paket ve sonraki güncellemeler) en yeni %20'lik (en az 40) dilimde sınanır; eğitim/sınama zaman sıralıdır, aynı olaydaki eğitim satırları ambargolanır. Geçme: iki sınıf var, `ll_model < ll_taban`, `AUC > 0.5`. Geçemezse paket YAZILMAZ, etkin paket aynen kalır, öğrenme sürer. **Zayıflık:** 40 işlemlik sınama zayıf bir testtir; hiç bilgi taşımayan (rastgele etiketli, 96 özellikli) bir model n=240'ta ölçülen ~%16, n=400'de ~%6 oranında şans eseri geçer (300 tohum taraması). Amaç "açıkça kötü modeli" durdurmaktır; `GERI_IZLE_MIN` geri dönüş denetimi aynen kalır.
- **Özellik tanımı sürümü (karar #8, 26.11):** `vol_*` özellikleri ölü mumlar (hacim 0, o=h=l=c) dışarıda bırakılarak hesaplanır (`OZELLIK_SURUM = 2`); önceki işlemler eski tanımla kaydedilmiştir ve atılmaz; `durum.json` `oz_karisik` oranı gösterir.
- **Kapı arızası (karar #10):** ML1 açıkken kapı/öğrenici kurulamazsa (`ml1_kapi_yok`) ya da öğrenici yokken paket bozuksa (`ml1_paket_bozuk`) yeni işlem AÇILMAZ; açık işlemler/çıkışlar yönetilmeye devam eder. Paket dosyası hiç yoksa (öğrenme aşaması) engel yoktur.
- **Parametre defteri (karar #9, yalnız kâğıt):** defter okunamazsa çıkışlar kv'deki son bilinen sürümle sürer; girişler kapalı kalır (`params_unavailable`).
- **Sahip adımları (P7-02 / P7-09):** güncelleme dalı koruması ve pano parolası canlıya geçişe ertelendi (bu pakette uygulanmadı).
- **Sanal ağırlık otomatik 0,5 (P1-b, yalnız kâğıt):** `golge_gercek` ölçümü (`docs/inceleme-200.md`, çıktı `var/learner/olcum/ozet.json`) gerçek kapanan işlemin gölge simülasyonunu (`ml1_sanal.simule`, aynı maliyet) yeniden koşar. En yeni 500 çözülmüş kıyasta `n >= ml1.ogrenme.kiyas_min_n` (30) iken yön uyumu `< kiyas_isaret_min` (0,85) ya da ort. `|ΔR| > kiyas_dr_maks` (0,30) ise öğrenici sanal satır ağırlığını `min(sanal_agirlik, kiyas_dusuk_agirlik)` (0,5) kullanır (`Ml1Ogrenici.etkin_sanal_agirlik`; yalnız DÜŞÜRÜR, ayar değerini yükseltmez; her adımda yeniden hesaplanır). `durum.json`'da `sanal_agirlik` (ayar) ve `sanal_agirlik_etkin`, her güncelleme satırında kullanılan ağırlık yazılır. 300'de uyum < %70 ise sahibe "sanal öğrenmeyi kapat" kararı sorulur (otomatik değil).

## Yayın sınavı (28.11.2026): çok dilimli, her başarısız denemede yükselen çıta

Eski sınav (tek sınama kümesi, ilk deneme: log-kaybı tabandan iyi + AUC > 0,5) gürültü modelini ilk denemede ~%21, dört denemede ~%47 oranında yayına alıyordu. Yeni sınav (`ml1_ogren.sina`):
- Son `K*m` satır (K = `sinama_dilim` = 4, `m = max(25, ceil(0,5 n) // K)`) K zaman sıralı dilime bölünür; her dilimin eğitimi kendinden öncekilerdir. Eğitimden iki şey çıkarılır: sınamayla aynı olaydaki satırlar (ambargo) ve etiketi (çıkışı) sınama dönemine sarkan satırlar (purge; çıkış bilinmiyorsa karar + 30 gün). n = 200'de 4 dilim x 25, ilk eğitim 100 satır; eğitim 80 satırın altına düşerse `sinama_yetersiz_veri`.
- Geçme: dilimlerin çoğunluğu (4'te 3) kendi sınavını geçer (log-kaybı < taban ve AUC > 0,5) VE havuz log-kaybı tabandan iyi VE havuz AUC >= 0,5 + z_k · se0 (`se0 = sqrt((n1+n0+1)/(12 n1 n0))`).
- Çıta: `z_k = min(1,645 + 0,30 (k-1), 3,0)`; `k` = deneme numarası (`durum.json` `sinama_deneme`; başarısız denemede +1, geçince -1, `sinama_yetersiz_veri` sayılmaz).
- Ayarlar `ml1.ogrenme`: `sinama_dilim`, `sinama_dilim_min`, `sinama_oos_oran`, `sinama_egitim_min`, `sinama_z0`, `sinama_z_artis`, `sinama_z_tavan`. Sınav kapatılamaz.

Yanlış geçiş tahmini (`iyilestirme/sim_sinav.py`, 2.000 tekrar, 63 gürültü girdisi, ridge 50, denemeler n = 200/300/400/500):

| Model | Eski: ilk deneme (200) | Eski: 4 denemede | Yeni: ilk deneme (200) | Yeni: 4 denemede |
|---|---|---|---|---|
| Bilgisiz (işe yaramaz) | %20,9 | %46,9 | %2,6 | %4,5 |
| Bilgisiz + taban oranı kayıyor | %21,3 | %48,2 | %2,5 | %3,8 |
| Zayıf gerçek sinyal (AUC ≈ 0,62) | %35 | %81 | %8,6 | %26 |
| Orta gerçek sinyal (AUC ≈ 0,68) | %51 | %97 | %22 | %70 |

Bedel bilinçli: gerçek ama zayıf bir model 200'de çoğunlukla geçemez; orta güçte sinyal ancak 400-500 satırda büyük olasılıkla geçer (yanlış model riski ayarlamaktansa geç model).

## Model arşivi ve kalibrasyon

- Her yayınlanan paket `var/learner/ml1_ogren/arsiv/` altına bayt bayt kopyalanır (`ml1_package-<sürüm>-<zaman>-<sha12>.json` + PSI referansı `.egitim.json` + `dizin.jsonl`); en yeni `arsiv_sakla` (50) paket tutulur. Arşiv hatası yayını geri almaz.
- Risk bantları (`ml1.risk_bantlari`) yalnız `kalibrasyon` karnesi tutuyorsa açıktır: ≥ `min_islem` (100) ML1 işlemi, ECE ≤ `ece_maks` (0,10), Brier ≤ taban, bantlar monoton. Tutmuyorsa düz %2. Ölçümler: `docs/inceleme-200.md`.
- Risk bant tablosu (01.12 sahip kararı: taban işlem riski %2 oldu; ML1 riski asla %2'nin üstüne çıkaramaz, `tavan` = 0,020; `config/engine.paper.json`):

  | Puan eşiği | Eski (taban %1) | Yeni (taban %2) |
  |---|---|---|
  | ≥ 0,50 | %0,5 | %1,0 |
  | ≥ 0,60 | %1,0 | %2,0 |
  | ≥ 0,70 | %1,5 | %2,0 (tavan) |
  | tavan | %1,5 | %2,0 |

  Eski bantlar tabana göre 0,5x / 1x / 1,5x idi; yeni bantlar aynı oranların 2 ile çarpımıdır, %2 üstü kırpılır. Keşif riski (`kesif_risk`) %0,5 kalır.

