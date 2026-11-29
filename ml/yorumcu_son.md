# Yorumcu raporu 2026-11-29

**SAYI HATASI**: yapay zekâ verilerde olmayan sayı yazdı (1.5). Bu sayılara güvenme; diğerleri verilerden.

Yalnız yorum: bu rapor hiçbir ayarı değiştirmez, işlem açıp kapatmaz. Kapanmış işlem n = 11.

## Bulgular

- **Genel tablo çok erken.** Toplam kapanmış işlem n = 11, yani yetersiz örnek, bu yüzden kesin sonuç çıkarmıyorum. Tablodaki net sonuç +0.47 R, ortalama +0.043 R. (R, bir işlemde riske edilen miktarın kaç katı kazanıldığını ya da kaybedildiğini gösteren ölçüdür.) Güven alt sınırı hesaplanamamış, çünkü gün sayısı 3 ve gereken en az 8. "En az 300 kapanmış işlem" şartı FAIL görünüyor. Masraflar 1.5 katına çıksa bile net +0.07 R ve bu şart PASS. Bu da n = 11 üzerinden, yani yetersiz örnek.

- **Dün (2026-11-28) için yorum yapılamaz.** Kapanan işlem n = 2, toplam 1.09 R. Bu yetersiz örnek, iyi ya da kötü gün diye değerlendirmiyorum.

- **Bot çok az işleme giriyor, çoğu sinyali eliyor.** Karar sayısı n = 1026. Bunların 19'u girildi, 1007'si atlandı. En sık red nedenleri:
  - stop_width: 568 (zararı durdurma mesafesi uygun bulunmadı)
  - arm_conflict: 213 (kollar arası çakışma)
  - session_closed: 102 (seans kapalı)
  - risk_denied: 57 (risk kontrolü izin vermedi)
  - etiket_rejim: 49 (piyasa durumu etiketi uymadı)

  Bu sayılar yeterli örnekten geliyor, ama reddin doğru ya da yanlış olduğunu bu tablo göstermiyor. Reddedilen sinyallerin sonradan ne yaptığı tabloda yok.

- **Piyasa durumlarında (rejim) kanıt yok.** Rejim başına işlem sayısı trend_down = 10 ve trend_up = 1, ikisi de yetersiz örnek. Pozitif sayılan rejim sayısı 0 ve bu şart FAIL. Rastgele girişle karşılaştırmada yüzdelik 18.2 (n = 11, p = 0.818). Yani botun girişleri rastgele girişten daha iyi diye gösterilemedi. Ama n = 11 olduğu için yetersiz örnek, bunu kesin kötü diye de okumuyorum.

- **Kayıplar ve kollar tek tek okunamayacak kadar az.** Beş kayıp kümesinin her birinde kayıp sayısı 1 (n = 1, yetersiz örnek). Kümelerin çoğu trend_down rejiminde short yönlü işlem. Tek kay
