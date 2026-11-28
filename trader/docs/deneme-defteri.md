# Deneme defteri (kaç şey denendi, bağımsız sınav ne zaman başladı)

Amaç: "iyi görünen" bir sonucun şans olup olmadığını (çoklu deneme düzeltmesi) ve hangi verinin kanıt sayıldığını tek yerde tutmak.
Aşağıdaki iki satır makine tarafından okunur; `trader_engine/olcumler.py` içindeki `DENEME_SAYISI` ve `TEMIZ_SINAV_BASI` sabitleriyle AYNI olmak zorundadır (`tests/test_deneme_defteri.py`).

```
DENEME_SAYISI = 130
TEMIZ_SINAV_BASI = 2026-11-26T17:11:00+00:00
```

## (a) Bugüne dek denenenler (her satır kaynağıyla; doğrulanamayan sayı uydurulmaz, "en az" yazılır)

| kalem | sayı | kaynak |
|---|---|---|
| Kurulum (setup) denemesi: bugün aktif 55 + sahip kararıyla kaldırılan 16 | 71 | `src/trader_ml/ml1/groups.py` doc-string'i ("55 kurulum ... 16 kurulum kaldırıldı"); commit `037309b` |
| Araştırma deneme kaydı (geri test / kapı raporları: r02, r03, s2, 19c ...) | 47 | `research/trial_registry.csv` (47 veri satırı) |
| Ek araştırma kaydı | 12 | `research/extra_registry.json` (12 kayıt) |
| **Toplam (alt sınır)** | **130** | 71 + 47 + 12 |

Sayılamayanlar (toplama KATILMADI, gerçek sayı bu alt sınırın üstündedir; "bilinmiyor, alt sınır 130"):
- Zaman dilimi varyantları: 15 dk giriş kolları kaldırıldı (`tests/engine/test_evren_sabit_26_11.py`); kaç varyantın denendiği depodan çıkarılamıyor.
- Parametre/sürüm taramaları: `research/jobs_*.txt` iş listeleri (arms 20, main 4, sweep 4, rerun 2 iş) kayıt defterindeki satırlarla çakışabildiği için çift sayılmamak üzere eklenmedi.
- ML model denemeleri (`docs/ml/`): sayılabilir bir kayıt yok.

Bu sayı `kol_karnesi` ölçümünün Bonferroni eşiğinde kullanılır: tek yönlü alpha = 0,10 / `DENEME_SAYISI`. Sayı alt sınır olduğu için eşik gerçekte olması gerekenden YUMUŞAKTIR.

## (b) İlan: bağımsız (temiz) sınav

Bağımsız (temiz) sınav = 26.11.2026 sıfırlamasından sonraki kâğıt işlemler. Mayıs-Ekim 2026 saklı dönemi 23.11.2026'da açıldı; artık kanıt sayılmaz (`trader_engine/holdout.py`, `KILIT_ACIK = True`).
Başlangıç anı: defterdeki ilk karar zamanı, beklenen 2026-11-26 17:11Z civarı.

**DOĞRULAMA DURUMU: DOĞRULANMADI.** Bu belgenin yazıldığı çalışma ortamında canlı kâğıt defteri yok (yalnız test geçici dosyaları); sabit, görevin beklediği değerle yazıldı. Sunucuda bir kez doğrulanmalı:
`sqlite3 <var>/learner/ledger.sqlite "select min(bar_close_ts) from decisions"` çıktısı ile bu belge ve `TEMIZ_SINAV_BASI` aynı değilse ikisi birlikte düzeltilir (tarihli not ile).
Etkisi: `r_buyukluk`, `kutuphane_payi`, `kol_karnesi` yalnız `decision_ts >= TEMIZ_SINAV_BASI` işlemleri sayar.

## (c) Kural

Bu tarihten sonra yapılan her yeni kurulum/ayar denemesi buraya satır olarak eklenir ve `DENEME_SAYISI` birlikte güncellenir. Sınav sayacı (`sinama_deneme`) sıfırlanmaz.
