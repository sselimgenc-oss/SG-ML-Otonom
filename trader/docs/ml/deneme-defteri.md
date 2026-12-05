# Deneme defteri (kaç şey denendi, bağımsız sınav ne zaman başladı)

Amaç: "iyi görünen" bir sonucun şans olup olmadığını (çoklu deneme düzeltmesi) ve hangi verinin kanıt sayıldığını tek yerde tutmak.
Aşağıdaki iki satır makine tarafından okunur; `trader_engine/olcumler.py` içindeki `DENEME_SAYISI` ve `TEMIZ_SINAV_BASI` sabitleriyle AYNI olmak zorundadır (`tests/test_deneme_defteri.py`).

```
DENEME_SAYISI = 131
TEMIZ_SINAV_BASI = 2026-11-26T20:00:00+00:00
```

## (a) Bugüne dek denenenler (her satır kaynağıyla; doğrulanamayan sayı uydurulmaz, "en az" yazılır)

| kalem | sayı | kaynak |
|---|---|---|
| Kurulum (setup) denemesi: bugün aktif 38 + 30.11 sahip kararıyla kaldırılan 4 + 5 + birleşen 8 + sahip kararıyla kaldırılan 16 | 71 | `src/trader_ml/ml1/groups.py` doc-string'i ("55 kurulum ... 16 kurulum kaldırıldı"); commit `037309b` |
| Araştırma deneme kaydı (geri test / kapı raporları: r02, r03, s2, 19c ...) | 47 | `research/trial_registry.csv` (47 veri satırı) |
| Ek araştırma kaydı | 12 | `research/extra_registry.json` (12 kayıt) |
| Tarihsel tohumlu gölge ML1 (yalnız puan) — 28.11 sonrası deneme | 1 | `research/ml1/tohum_egit.py`; `olcumler.tohum_golge` (karara karışmaz, kuralı önceden yazılı) |
| **Toplam (alt sınır)** | **131** | 71 + 47 + 12 + 1 |

Sayılamayanlar (toplama KATILMADI, gerçek sayı bu alt sınırın üstündedir; "bilinmiyor, alt sınır 131"):
- Zaman dilimi varyantları: 15 dk giriş kolları kaldırıldı (`tests/engine/test_evren_sabit_26_11.py`); kaç varyantın denendiği depodan çıkarılamıyor.
- Parametre/sürüm taramaları: `research/jobs_*.txt` iş listeleri (arms 20, main 4, sweep 4, rerun 2 iş) kayıt defterindeki satırlarla çakışabildiği için çift sayılmamak üzere eklenmedi.
- ML model denemeleri (`docs/ml/`): sayılabilir bir kayıt yok.

`kol_karnesi` (29.11'den beri fikir grubu karnesi) artık bu sayıyı kullanmaz: karar birimi ML1'in 18 fikir grubudur ve çoklu test düzeltmesi 18 grup üzerindendir (tek yönlü alpha = 0,10 / 18). Bu bir kural değişikliğidir, yeni kurulum/ayar denemesi değildir; `DENEME_SAYISI` değişmedi.

## (b) İlan: bağımsız (temiz) sınav

Bağımsız (temiz) sınav = 26.11.2026 sıfırlamasından sonraki kâğıt işlemler. Mayıs-Ekim 2026 saklı dönemi 23.11.2026'da açıldı; artık kanıt sayılmaz (`trader_engine/holdout.py`, `KILIT_ACIK = True`).
Başlangıç anı: defterdeki ilk giriş zamanı, 2026-11-26T20:00Z.

**DOĞRULAMA DURUMU: doğrulandı 28.11, sunucu defteri: ilk giriş 2026-11-26T20:00Z** (`SELECT MIN(entry_ts), COUNT(*) FROM trade_entries` → `2026-11-26T20:00:00.000Z|19`).

Etkisi: `r_buyukluk`, `kutuphane_payi`, `kol_karnesi` yalnız `decision_ts >= TEMIZ_SINAV_BASI` işlemleri sayar.

## (c) Kural

Bu tarihten sonra yapılan her yeni kurulum/ayar denemesi buraya satır olarak eklenir ve `DENEME_SAYISI` birlikte güncellenir. Sınav sayacı (`sinama_deneme`) sıfırlanmaz.
