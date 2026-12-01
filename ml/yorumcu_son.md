# Yorumcu raporu 2026-12-01

Yalnız yorum: bu rapor hiçbir ayarı değiştirmez, işlem açıp kapatmaz. Kapanmış işlem n = 24.

## Bulgular

- **Genel sonuç:** Şimdiye kadar kapanan işlem sayısı n=24, yani yetersiz örnek. Net sonuç -2.96 R, ortalama -0.124 R. R, bir işlemde riske edilen miktarın birimidir. Güven alt sınırı hesaplanamadı, çünkü gün sayısı 5 < 8. Kesin bir sonuç çıkarılamaz.
- **Dün (2026-11-30):** Kapanan işlem n=4, yani yetersiz örnek. Toplam -0.03 R. Bu rakamdan bir şey çıkarılamaz.
- **Alınmayan sinyaller:** "stop_width" (stop mesafesi çok geniş) en sık red nedeni; 1368 kez çıktı. Alınmayan 277 sinyalin (n=277) toplamı -421.44 USD. Yani alınsalardı kayıp yazacaklardı ve bu filtre şimdilik işe yarıyor gibi görünüyor. "arm_conflict" (başka bir kol aynı anda işlemdeydi) için n=101, toplam -21.31 USD. "session_closed" için n=49, toplam 5.02 USD. Küçük örnekler: "etiket_rejim" n=25, "risk_denied" n=16, "rr_below_min" n=4. Üçü de yetersiz örnek, sonuç çıkarılamaz.
- **Kollar (strateji kolları):** Tüm kolların n değeri 30'un altında, yani hepsi yetersiz örnek. En çok işlemi GF1-UCLU@1h yaptı: n=4, toplam -1.37 R, yetersiz örnek. Hangi kolun iyi veya kötü olduğu söylenemez. Kol çatışması kayıplarında da çoğu kolun n değeri 0, yani "alınsaydı ne olurdu" hesaplanamıyor.
- **Rastgele girişle kıyas ve masraf testi:** Rastgele giriş yüzdeliği 23.4 (n=24), yetersiz örnek. Bu, botun girişlerinin rastgele girişlere göre üstünlük göstermediği anlamına gelir, ama örnek küçük olduğu için kesin değil. Masraflar 1.5 katına çıksaydı net -3.69 R olurdu (n=24, yetersiz örnek).
