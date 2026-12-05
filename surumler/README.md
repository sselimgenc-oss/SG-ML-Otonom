# Geri getirilen sürümler (birleşik)

Silinmiş dallardan geri getirilen sürümler, her biri kendi klasöründe. Hiçbir dosya değiştirilmedi.
Bu commit'in dört ebeveyni orijinal commit'lerdir; her birinin tam git geçmişi bu daldan erişilebilir.

| Klasör | Kaynak dal | Commit | Tarih (TSİ) | İçerik |
|---|---|---|---|---|
| `0312-ana-sistem/` | claude/charming-hawking-ab5w5q | 98f9441 | 3 Ara 11:32 | 3 Ara 18:45'teki ana sistem: trader motoru, ML1, kollar, pano, Telegram (öğrenilmiş ML verisi ve eski sonuçlar bu sürümde zaten silinmişti) |
| `0312-kitap-kurallar/` | kitap-kurallar | d44bfd0 | 3 Ara 12:35 | 205 kitaptan 3.078 price action kuralı, PA sağlamlık testleri. **Taşındı:** `arastirma/kurallar/kitap-pa/` ve `arastirma/kurallar/pa_test/` |
| `0312-canli-durum/` | canli-durum | 51101f9 | 3 Ara 18:15 | Sahte para botunun ML durum dosyaları |
| `0212-tam-surum/` | claude/charming-hawking-ab5w5q | 7be6fcf | 2 Ara 14:39 | 3 Ara silmesinden önceki tam sürüm (öğrenilmiş veri ve sonuçlar dahil) |
| `arastirma/kaynaklar/kitap-kartlari/` | main | 9335b44 | 5 Ara | PDF kitaplığından çıkarılmış 3.401 özet kart ve 12.947 fikir (strateji, risk, özellik, doğrulama); yalnız yerel dosya yolları kaldırıldı |
| `2511-dl1-m1-surum/` | claude/charming-hawking-ab5w5q | a57dd94 | 25 Kas 16:51 | DL1 derin öğrenme (PyTorch) kodu ve eğitilmiş paketleri (`trader/research/dl1`, `trader/models/dl1`) ile M1 modeli (`trader/models/pa_proposer`, `trader_ml/pa_proposer`) bulunan son sürüm |
| `2611-ml1-paketli-surum/` | claude/charming-hawking-ab5w5q | 1fd021c | 26 Kas 16:43 | Eğitilmiş ML1 paketinin (`trader/models/ml1/ml1_package.json`) bulunduğu son sürüm |

## Makine öğrenmesi nerede

- **ML1** (meta-filtre, kendi kodun): `trader/src/trader_ml/ml1` her sürümde var; eğitilmiş paket yalnız `2611-ml1-paketli-surum/` içinde.
- **DL1** (PyTorch derin öğrenme): kod ve modeller yalnız `2511-dl1-m1-surum/` içinde; 25 Kas sonrası silinmiş.
- **M1** (pa_proposer, gece yeniden eğitim): yalnız `2511-dl1-m1-surum/` içinde; 26 Kas sadeleşmesinde kaldırılmış.
- **Motor** (`trader/src/trader_engine`): en kapsamlı hali `0212-tam-surum/` (76 dosya, strateji kolları dahil); `0312-ana-sistem/` içinde kollar silinmiş (59 dosya).
