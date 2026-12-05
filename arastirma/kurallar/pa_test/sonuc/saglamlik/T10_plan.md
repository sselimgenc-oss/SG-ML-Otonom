# T10 paper-forward plani

Statu: TEST_PROTOKOL.md sec. T10. Hicbir esik degistirilmedi.

## Karar
T9 go/no-go GECMEDI veya A listesi bos: paper'a gidecek config YOK.
Basarisiz kurallar: ['F1', 'F2', 'F3']

## Kimler

Strateji kodu ve parametreler T1-T9 icin kullanilan commit'te dondurulur; her degisiklik saati sifirlar. B listesi paper'a gitmez (sahip varsayilani).

## Boyutlandirma
Her config 1/K paper sermaye; config icinde her sembol 1/A_sinif (kripto 20); her birim = o dilimin 1/max_birim'i (motorla ayni, max_birim=3 bu config icin). 1x'ten fazla kaldirac yok.

## Kayit semasi (append-only; T10_log_semasi.csv)
- signal: ts_bar_kapanis, kod, sembol, tf, yon, giris_tipi, seviye, stop, hedef, sinyal_fiyati
- fill: ts_dolum, dolum_fiyati, birim_no, nominal, komisyon
- exit: ts_cikis, cikis_fiyati, cikis_sebebi (stop|hedef|sinyal|ters), komisyon, fonlama_toplam, net_getiri
- daily: gun, config, ozkaynak, acik_pozisyon_sayisi, portfoy_ozkaynak
- shadow backtest (gunde bir kez, taze veri, S2 ayarlari, paper donemi): kod, sembol, tf, yon, giris_bar, bt_giris, bt_cikis, bt_getiri, kayma_giris = yon*(dolum-bt_giris)/bt_giris, kayma_cikis
- eksik/fazla islemler: backtest eslesmesi olmayan paper islemleri ve paper eslesmesi olmayan backtest islemleri

## Sure
En az 90 takvim gunu VE portfoy genelinde >=100 kapanmis islem. Kesin ust sinir 180 gun (180. gunde eldekiyle karar). Config bireysel olarak >=30 kapanmis islemden sonra degerlendirilir.

## Basari olcutleri (hepsi saglanmali)
- L1 uygulama sadakati: eslesen / max(paper, backtest islem sayisi) >= 0.90
- L2 maliyet: taraf basina ortalama gerceklesen toplam maliyet (komisyon + |olumsuz kayma|) <= 0.0015
- L3 sonuc: portfoy paper net getiri >= 0 VE paper PF >= 1.00
- L4 tutarlilik: paper final ozkaynak >= uye configlerin S2 OOS islemlerinin T6-(b) tarzi bootstrap'inin %5'lik dilimi (paper donemindeki islem sayisinda; M=5000, test_no=6, key="PORTFOY")
- L5 dusus: portfoy paper max DD <= 0.15

## Durdurma anahtarlari
- portfoy paper DD > 0.20 -> her sey durur
- >=30 kapanmis islemli config'in kumulatif paper getirisi kendi bootstrap'inin %1'lik diliminin altinda -> yalniz o config durur (sermayesi atil, yeniden agirliklandirma yok)
- ilk 50 islemden sonra L1 eslesme orani < 0.70 -> dur, botu duzelt, saat sifirlanir

## Sonrasi
L1-L5 hepsi gecerse gercek para adayi (ayri sahip karari). Biri bile basarisizsa gercek para yok; sonuclar oldugu gibi raporlanir.
