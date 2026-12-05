# Kural Kataloğu Özeti

Üretici: `arastirma/araclar/katalog_olustur.py` → `kurallar/katalog.csv`.

## Kaynak başına kural sayısı

| Kaynak | Kural |
|---|---|
| kitap-pa/eski_kollar_ham.csv | 58 |
| kitap-pa/price_action.csv | 3078 |
| yeni-kollar/kurallar.jsonl | 443 |
| yeni-kollar/kurallar_pa.jsonl | 98 |
| yeni-kollar/kurallar_pa_opus.jsonl | 690 |
| yeni-kollar/kurallar_pa_sonnet.jsonl | 329 |
| otonom-arastirma/price-action-kural-katalogu.md | 58 (ayrı eklenmedi; = eski_kollar_ham.csv) |

**Toplam kural: 4696; tekil kural (tekrar grubu): 4598; ≥2 üyeli grup: 70 (168 satır).**
Satır bazında: tam eşleşme üyesi 89, yakın eşleşmeye karışan 81.

## Kaynaklar arası çakışma (ortak tekrar grubu sayısı; köşegen = kaynağın dahil olduğu ≥2 üyeli grup)

| | eski_kollar_ham | price_action | kurallar | kurallar_pa | kurallar_pa_opus | kurallar_pa_sonnet |
|---|---|---|---|---|---|---|
| eski_kollar_ham | 0 | 0 | 0 | 0 | 0 | 0 |
| price_action | 0 | 68 | 0 | 0 | 0 | 0 |
| kurallar | 0 | 0 | 2 | 0 | 0 | 0 |
| kurallar_pa | 0 | 0 | 0 | 0 | 0 | 0 |
| kurallar_pa_opus | 0 | 0 | 0 | 0 | 0 | 0 |
| kurallar_pa_sonnet | 0 | 0 | 0 | 0 | 0 | 0 |

## En büyük 10 tekrar grubu

- T00636 (10 satır, 1 kaynak, yön=?): bugunun kapanisi gun onceki kapanis ise satin alin
- T00634 (6 satır, 1 kaynak, yön=?): gunluk asiri kapanisa girin
- T01433 (6 satır, 1 kaynak, yön=?): uzerinde uzun pozisyonlar
- T00638 (4 satır, 1 kaynak, yön=long): bugunku fiyat getirisi gunluk sigmanin iki katindan buyukse uzun girin
- T00642 (4 satır, 1 kaynak, yön=?): ikinci dereceden gostergenin gunluk cikisina girin
- T00645 (4 satır, 1 kaynak, yön=?): art arda uc yukselis haftasinda uzun girin art arda uc dusus haftasinda kisa girin
- T00650 (4 satır, 1 kaynak, yön=?): kapanislar son yuksek seviyenin uzerine ciktiginda uzun girin fiyatlar son dusuk seviyenin
- T01056 (3 satır, 1 kaynak, yön=long): buradan al
- T01058 (3 satır, 1 kaynak, yön=short): burada kisa
- T01077 (3 satır, 1 kaynak, yön=?): daha dusuk bir tf girisi

## Opus / Sonnet / PA jsonl yorumu

- kurallar_pa_opus ↔ kurallar_pa_sonnet: 0 ortak grup (küçük kaynağın 0.0%'i).
- kurallar_pa ↔ kurallar_pa_opus: 0 ortak grup (küçük kaynağın 0.0%'i).
- kurallar_pa ↔ kurallar_pa_sonnet: 0 ortak grup (küçük kaynağın 0.0%'i).
- kurallar ↔ kurallar_pa_opus: 0 ortak grup (küçük kaynağın 0.0%'i).
- Yorum: kaynaklar arası ortak grup yok (yön kısıtı kaldırılınca da 0); opus/sonnet/pa farklı kitap veya farklı ifadeyle çıkarılmış, J≥0,7 düzeyinde birbirinin tekrarı değil. Kavramsal örtüşme olabilir, eşik düşürülerek ayrıca bakılmalı.

## Mevcut `grup` alanı (gruplu.csv) ayrı sinyal

- Mevcut 637 grup, 1291 satır. Bunların 538 tanesi bizim tekrar grubunda tamamen tek parça; kalanı bizim yöntemle birden çok gruba bölünür (mevcut grup 'giriş mantığı' benzerliği, bizimki metin benzerliği).

## Yöntem ve eşikler

- Normalize: küçük harf, Türkçe karakter sadeleştirme, sayı ve noktalama atılır. Metin = giriş+stop+hedef.
- Tam eşleşme: giriş dolu, aynı yön, normalize (giriş, stop, hedef) üçlüsü aynı.
- Yakın eşleşme: token kümesi (uzunluk>2) Jaccard ≥ 0.7, en az 5 token, aynı yön; prefix-filtre ters indeksle blocking. Gruplar union-find (geçişli; zincirleme birleşme olabilir).

## Ek: kitap + sayfa tabanlı olası tekrarlar (`araclar/sayfa_cakisma.py`)
Kelime benzerliği aynı kuralın farklı ifadelerini kaçırıyor. Bu yüzden ikinci bir sinyal eklendi: farklı kaynaklarda aynı kitap, aynı sayfa (±1) ve uyumlu yön.
Sonuç: **151 olası tekrar grubu, 721 kural** (`olasi_tekrar_grubu` sütunu). En büyük çakışma opus × sonnet: 109 grup. Sonnet'in okuduğu 20 kitabın tamamı opus'ta da var. Bu dosyalar aynı kitapların iki modelle ayrı ayrı okunması.
Diğer çakışmalar: pa × opus 37, kurallar × price_action 13, pa × sonnet 13, kurallar × opus 5, kurallar × sonnet 4, opus × price_action 2.
Bu gruplar "olası" tekrardır: aynı sayfada birden fazla farklı kural olabilir. Kesin karar için grup içi okuma gerekir.
