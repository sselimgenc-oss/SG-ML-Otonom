# Yorumcu raporu 2026-11-30

Yalnız yorum: bu rapor hiçbir ayarı değiştirmez, işlem açıp kapatmaz. Kapanmış işlem n = 18.

## Bulgular

- **Dün (2026-11-29):** Kapanan işlem sayısı n=7, toplam sonuç -1.45 R. R, bir işlemde göze alınan zararın katıdır. Bu bir **yetersiz örnek**, kesin sonuç çıkarılamaz.

- **Reddedilen sinyaller:** Bot toplam n=1642 karar verdi. 22'sinde işleme girdi, 1620'sinde girmedi. En sık red nedeni `stop_width` (n=1004). Bu, zarar durdurma mesafesinin uygun bulunmaması demek. İkinci neden `arm_conflict` (n=294). Bu, iki strateji kolunun çakışması demek. Alınmay
