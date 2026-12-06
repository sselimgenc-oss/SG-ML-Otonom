# Oturum talimatı (MA, A, B)

Görev: kendi strateji setini hazır betikle yeniden koşmak ve iki çıktı dosyasını teslim etmek. Yorum, seçim, düzeltme yok.

1. Depoda `claude/epic-pascal-mqp2lj` dalının güncel halini al (bu klasör ve `veri/` orada).
2. Çalıştır (OTURUM yerine kendi adın: `MA`, `A` ya da `B`):
   ```
   cd trader/research/adil_test
   python3 -m unittest test_cekirdek
   python3 kos.py OTURUM
   ```
   Gereken: python3, numpy, pandas. İnternet gerekmez. Süre: MA yaklaşık 10 sn, A 2 dk, B 5 dk.
3. Son satır `BİTTİ ...` ile başlamalı. Teslim: `cikti/olcum_OTURUM.csv` ve `cikti/kos_OTURUM.json` (yalnız bu iki dosyayı commit et) ve `BİTTİ` satırının aynısı.

Yasaklar:
- Hiçbir kodu, eşiği, veriyi, strateji dosyasını değiştirme. `karar.py` çalıştırma (karar üç dosya toplanınca verilir).
- Hata, `VERI BOZUK` ya da testlerde başarısızlık çıkarsa DUR; çıktıyı aynen bildir. Düzeltmeye çalışma, sayı uydurma.
- Çıktı dosyalarını elle düzenleme.
