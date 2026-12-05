# Araştırma

| Klasör | İçerik |
|---|---|
| `kaynaklar/kitap-kartlari/` | PDF kitap kütüphanesinden çıkarılmış 3.401 özet kart: konu, puan (0-5), projeye uyarlanmış fikirler (strateji, risk, özellik, doğrulama, ML). `derin_kartlar.jsonl`: ML ve algoritmik trading kitaplarının bölüm bölüm derin okuması. Alanlar için klasördeki README'ye bakın. |
| `araclar/arsiv-tarama/` | PDF kütüphanesinden kart üreten betikler (`kitap_on.py` → `kart_batch.py` → `derin_oku.py`). Yerel PDF klasörü ve Anthropic API anahtarı gerekir. |
| `araclar/katalog_olustur.py`, `sayfa_cakisma.py` | Kural kataloğu betikleri. Girdileri olan `kurallar/` klasörü silindiği için şu an çalışmazlar. |
