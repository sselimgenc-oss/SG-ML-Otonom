# Etiket kodları (`etiketler.txt`: aday_no|tetik|ek_kosul|yon|cikis|periyot; aday_no = kart_fikirleri.json sırası, 0'dan)

- Tetik: KS iki MA kesişimi, FK fiyatın MA'yı kesmesi/kapanış tarafı, GC MA'ya geri çekilme, KR MA/pivot kırılımı, ZB zarf/bant dışına kapanış (trend yönü), OD ortalamaya dönüş, DZ MA dizilimi oluşumu, SK sıkışma kırılımı, OS osilatör tetiği (MA koşullu), MUM mum formasyonu tetiği (MA koşullu), FL yalnız filtre, CK yalnız çıkış.
- Yön: T trend yönünde, K karşı yön.
- Çıkış: TS ters sinyal, IZ MA izleyen stop, SH sabit stop/hedef (kartta), OR ortalamaya dönüşte çık, OS osilatör eşiğinde çık, FK fiyat MA'yı geçince, KS MA kesişiminde, Y kartta yok.
- Periyot: kartta yazan; `?` kartta yok. HL = yüksek/düşük fiyata uygulanmış MA.
- Strateji kimliği: tetik + ek koşul + yön + çıkış + periyot (MA türü SMA/EMA ayrımı yok sayılır). `periyotlu_100.json` periyotu belli 100 giriş stratejisidir.
