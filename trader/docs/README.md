# Belgeler

| Klasör | Konu |
|---|---|
| `motor/` | Motor mimarisi: veri akışı, saat/mum, broker, emir/pozisyon, backtest, canlı broker, risk kademesi |
| `strateji/` | Strateji, rejim, çıkış kipleri, karşı-olgu, alınmayan sinyaller, etiket kuralları, kâğıt değerlendirme planı |
| `ml/` | ML1 filtresi, holdout/PBO, gölge deney, kapı raporları, deneme defteri |
| `risk/` | Risk kilidi, bütçe, ban kalıcılığı |
| `veri/` | Veri toplama, defter şeması |
| `arayuz/` | Panel, Telegram, rapor paketi, pano ekran görüntüleri |
| `operasyon/` | Sunucu kurulumu, sağlık izleme, e2e, canlıya geçiş hazırlığı |
| `denetim/` | ML denetimi, mutasyon testi, Fable strateji denetimi |
| `devir/` | Devir notu, karar kaydı, karşılaştırma raporları |
| `standart/` | Ortak öğrenme paketi, Telegram ve günlük özet standartları |

Kökte kalanlar: `guncel-rakamlar.md` (en güncel ölçümler).

## ML kod haritası
ML kodu şu an beş yere dağılmış durumda. Kod taşınmadı, çünkü import yolları ve yaklaşık 300 test dosyası etkilenir. Birleştirme ayrı bir iş olarak ele alınmalı.

| Yer | Görev | Durum |
|---|---|---|
| `src/trader_engine/ml1_ogren.py`, `ml1_gate.py`, `ml1_sanal.py`, `holdout.py` | Canlı öğrenme, kapı, sanal etiket, holdout | **Kullanımda** |
| `src/trader_core/ml_package.py`, `ml1_gorunum.py`, `drift_monitor.py` | Model paketi, görünüm, drift izleme | Kullanımda |
| `src/trader_ml/ml1/` | Çevrimdışı tablo/eğitim/değerlendirme | Fable denetimi: etiket üretemiyor, fiilen ölü |
| `src/trader_ml/walkforward.py` | Purged walk-forward ızgarası | Çağıran yok, ölü |
| `research/ml1/`, `research/pbo_*.py`, `holdout_muhur.py` | Araştırma betikleri | Tek seferlik |
| `paket/ortak_ogrenme/` | Paylaşılan öğrenme paketi (ders, karne, drift) | Ders sistemi kaldırıldı; kısmen eski |

Ayrıntı: `denetim/fable-strateji-denetimi-2026-12-05.md`, madde 6 ve 9.
