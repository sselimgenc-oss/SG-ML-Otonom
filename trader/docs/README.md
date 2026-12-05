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

**Tasarım belgeleri de burada (5 Aralık'ta `arastirma/otonom-arastirma/` altından taşındı):**
- `motor/`: `motor-tasarimi.md`, `mimari-taslak.md`, `backtest-raporu-v1.md`
- `ml/`: `ml-faz-tasarimi.md`, `ml-guclendirme-plani.md`, `aile-ml-spec.md` (eskiden `motor/` altındaydı)
- `strateji/`: `strateji-v1.md`, `strateji-iyilestirme-plani.md`, `karar-notu-strateji-2026-11-18.md`
- `risk/`: `risk-kademe-kurali.md`
- `devir/`: `faz-plani.md`, `tasarim-kararlari.md`, `parca-plani-denetim.md`, `repo-denetim-onay-listesi.md`
- `denetim/dis-denetim/`: 17-18 Kasım dış denetim raporu ve triyajlar

## ML kod haritası
Katmanlar bilerek ayrı: `trader_ml/ml1` ML çekirdeği, `trader_engine/ml1_*` motorun ona köprüsü. Kilit bayrağının tek kaynağı `trader_engine.holdout.KILIT_ACIK`.

| Yer | Görev | Durum |
|---|---|---|
| `src/trader_engine/ml1_ogren.py`, `ml1_gate.py`, `ml1_sanal.py`, `holdout.py` | Canlı öğrenme, kapı, sanal etiket, holdout | **Kullanımda** |
| `src/trader_core/ml_package.py`, `ml1_gorunum.py`, `drift_monitor.py` | Model paketi, görünüm, drift izleme | Kullanımda |
| `src/trader_ml/ml1/` | Model, özellik, grup, hız, tarama (motor kullanır) | Kullanımda |
| `research/ml1/` (tohum eğitimi, servis paritesi, paketler), `research/pbo_*.py`, `holdout_muhur.py` | Araştırma betikleri | Tek seferlik |
| `paket/ortak_ogrenme/` | Başka botla paylaşılan öğrenme paketi (ders, karne, drift) | Uyum testleriyle korunuyor |

Kaldırılan (5 Aralık): `trader_ml/walkforward.py`, `guards.py`, `config.py` ve etiket üretemeyen çevrimdışı eğitim hattı (`ml1/train.py`, `table.py`, `build.py`, `evaluate.py` ile `research/ml1/build_table.py`, `train_eval.py`). Motor bunları kullanmıyordu.

Ayrıntı: `denetim/fable-strateji-denetimi-2026-12-05.md`, madde 6 ve 9.
