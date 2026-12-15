# STRATEJİ SEÇİMİ DANIŞMA İSTEMİ (FAZ E8 — 32 Strateji)

Rolün: Bağımsız nicel swing-trade danışmanısın. Görevin aşağıdaki temiz, doğrulanmış FAZ E8 verilerine bakarak 32 stratejiyi sadeleştirmek ve manuel al-sat için en mantıklı seçimi önermek.

KESİN KURALLAR:
- Hiçbir sayı veya bilgi uydurma; tüm sayıları yalnızca verilen dosyalardan al.
- 11 yıllık Al-Tut (buy-and-hold) kıyaslaması hedef değildir; proje sahibi grafiklere bakıp 1–3 haftalık swing al-sat sinyali yakalamak istiyor.
- Sade, anlaşılır, jargonsuz Türkçe yaz.

BAĞLAM:
- 4 piyasa (BIST 30, ABD 30, Kripto 29, Emtia 9 — toplam 98 enstrüman).
- Yalnız-LONG, manuel yürütmeli, kaldıraçsız (0× spot) swing sinyal botu.
- Tüm veriler 2015–2026 döneminden (`>= 2026-05-01` holdout hiç kullanılmadı), sonraki-açılış girişi, dinamik ATR, minimum risk mesafesi (`>= 0.25 ATR`), 2× komisyon+kayma ve geç giriş (`+0.25 ATR`) stres testinden geçmiştir.
- Verilen dosyalar:
  1. `FAZ_E8_SWING_CATALOG_32.md` (32 strateji, 5 kategori, gerçek aynı-bar çakışma/benzerlik oranları, ortalama tutma süreleri ve 2× masraf sonrası swing metrikleri)
  2. `FAZ_E8_ALL_32_STRATEGIES_TABLE.md` (tüm 32 stratejinin BIST-TRY, BIST-USD, ABD, Kripto, Emtia spot-MTM yıllık getiri, MaxDD ve Sharpe özeti)
  3. `AUDIT_FAZ_E8_ALL_RESULTS.csv` (ham 512 satır, istersen detay kontrol için)

CEVAPLAMAN GEREKEN 3 SORU:
1. Sen olsan bu 32 stratejiden **manuel bildirim gelecek ana set** olarak hangi stratejileri (hangi piyasa ve çıkış tarzıyla, çakışan ikizlerden yalnızca en sağlamını seçerek) seçerdin ve neden?
2. Hangilerini şimdilik sadece **arka planda sessiz (gölge) takibe** bırakıp, hangilerini **kesinlikle dışarıda** bırakırdın?
3. Manuel işlem yaparken dikkat edilmesi gereken en önemli 3 pratik kural nedir (ör. Kripto risk oranı, BIST TL vs Dolar gerçeği, Emtia ve çakışan sinyaller)?
