# Yorumcu raporu 2026-12-02

UYARI: bir önerinde 'Nasıl ölçülür' yok.

Yalnız yorum: bu rapor hiçbir ayarı değiştirmez, işlem açıp kapatmaz. Kapanmış işlem n = 1.

## Bulgular

- **Dün (2026-12-01):** Hiç işlem kapanmadı (n = 0, kapanan_n 0, toplam_R 0.0). Bu yetersiz örnek, dünle ilgili bir sonuç çıkarılamaz.
- **Toplam sonuç:** Şimdiye kadar yalnızca 1 işlem kapandı (n = 1). Bu işlem IN1-KUMO@1h kolunda, toplam_R -0.18. Bu yetersiz örnek, kolun iyi ya da kötü olduğuna dair kesin sonuç çıkarmıyorum. Rastgele giriş yüzdeliği 41.6 (n = 1); bu da yetersiz örnek.
- **Bot çok seçici davrandı:** 5653 karardan (n = 5653) yalnızca 61'inde işleme girdi, 5592'sinde atladı. En sık red nedenleri şunlar:
  - stop_width (stop mesafesi şarta uymadı): 2232
  - arm_conflict (aynı anda başka bir kol zaten işlemdeydi): 1743
  - risk_denied: 619
  - etiket_rejim: 426
  - entry_gate_closed: 322
- **Alınmayan sinyaller (tabloya göre varsayımsal sonuç):**
  - stop_width: n = 486, toplam_pnl_usd -877.0. Bu reddedilen sinyaller alınsaydı eksi yazacaktı. Bu, filtrenin zarar yazacak sinyalleri ayıkladığına işaret ediyor.
  - arm_conflict: n = 165, toplam_pnl_usd -38.0.
  - etiket_rejim: n = 39, toplam_pnl_usd -23.29.
  - risk_denied: n = 31, toplam_pnl_usd 6.96.
  - session_closed: n = 60, toplam_pnl_usd 2.66.
  - ml_filter (n = 1), rr_below_min (n = 4) ve order_failed (n = 1) yetersiz örnek, bunlardan sonuç çıkarmıyorum.
- **Kol çatışması kayıpları:** Neredeyse tüm kollarda "alınsaydı ne olurdu" ölçülemedi, çünkü n = 0. Bunun iki istisnası da yetersiz örnek:
  - GF1-BAYRAK@1h: n = 2, toplam_R -2.31.
  - GF1-KAMA@1h: n = 1, toplam_R -0.58.

  Haftalık özetteki IN1-VWAP@1h (29 kayıp), IN1-HIZLIMA@1h (21 kayıp) ve diğer kollar için de "alınsaydı" sonucu n = 0. Çatışma yüzünden kaçan fırsatın değeri şu an bilinmiyor.

## Öneriler

Öneri 1: stop_width ayarına şimdilik dokunma, sadece izleme
  Nasıl ölçülür: belirtilmedi (model atladı).
