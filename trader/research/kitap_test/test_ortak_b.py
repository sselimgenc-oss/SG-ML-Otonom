"""İleriye bakmama testi: ortak_b'deki HER açık fonksiyon BTC_1d'nin tamamında ve son 300 barı kesilmiş halinde
çalıştırılır; ortak geçmişte (kesik verinin tüm barları) çıktılar birebir aynı olmalıdır. Tek kesim noktası, sızıntı
tam o noktaya denk gelmezse kaçırabildiği için (negatif kontrol bunu gösterdi) ardışık 300..330 kesimlerinin hepsi denenir.
Çalıştır: python test_ortak_b.py
"""
import inspect, sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import ortak_b as B

KESIMLER = range(300, 331)
oku = lambda ad: pd.read_csv(Path(__file__).parent / "data" / f"{ad}.csv", index_col=0, parse_dates=True)
df = oku("BTC_1d")

# df dışında zorunlu argümanı olan ya da birden çok kipte denenmesi gereken fonksiyonlar
OZEL = {
    "bolgede": [lambda d: B.bolgede(d, d.low.shift(3), d.high.shift(3))],
    "htf_uygula": [lambda d: B.htf_uygula(d, "W", B.swing_yapisi), lambda d: B.htf_uygula(d, "M", lambda h: B.ema(h.close, 3))],
    "olculen_hedef": [lambda d: B.olculen_hedef(B.range_tespit(d).ust, B.range_tespit(d).ust - B.range_tespit(d).alt, 1)],
    "kirilim": [lambda d: B.kirilim(d, yon=1), lambda d: B.kirilim(d, yon=-1), lambda d: B.kirilim(d, B.trend_cizgisi(d).ust, 1, B.trend_cizgisi(d).ust_egim)],
    "sahte_kirilim": [lambda d: B.sahte_kirilim(d, yon=1), lambda d: B.sahte_kirilim(d, yon=-1)],
    "retest": [lambda d: B.retest(d, yon=1), lambda d: B.retest(d, yon=-1)],
    "divergence": [lambda d: B.divergence(d, "rsi"), lambda d: B.divergence(d, "macd")],
    "cift_tepe": [lambda d: B.cift_tepe(d), lambda d: B.cift_tepe(d, adet=3)],
    "cift_dip": [lambda d: B.cift_dip(d), lambda d: B.cift_dip(d, adet=3)],
    "onceki_seviyeler": [lambda d: B.onceki_seviyeler(d, "D"), lambda d: B.onceki_seviyeler(d, "W")],
    "fib_bolgesinde": [lambda d: B.fib_bolgesinde(d), lambda d: B.fib_bolgesinde(d, *B.V["ote"])],
}
# BTC_1d'de doğası gereği boş kalan fonksiyonlar ayrıca uygun veride de denenir (gün içi seans, üst zaman dilimi, boşluk)
EK = [("seans_araligi", "BTC_4h", lambda d: B.seans_araligi(d, 0, 8)), ("seans_araligi", "BTC_4h", lambda d: B.seans_araligi(d, 8, 16)),
      ("htf_uygula", "BTC_4h", lambda d: B.htf_uygula(d, "D", B.swing_yapisi)), ("htf_uygula", "BTC_4h", lambda d: B.htf_uygula(d, "12h", B.guclu_trend)),
      ("onceki_seviyeler", "BTC_4h", lambda d: B.onceki_seviyeler(d, "D")), ("bosluk", "SPX_1d", B.bosluk)]


def fonksiyonlar():
    return sorted(k for k, f in vars(B).items() if inspect.isfunction(f) and f.__module__ == "ortak_b" and not k.startswith("_"))


def ayni(tam, kesik):
    """Kesik verinin çıktısı, tam verinin çıktısının aynı barlarıyla aynı mı? (NaN == NaN)"""
    tam = tam.loc[kesik.index]
    if type(tam) is not type(kesik) or tam.shape != kesik.shape: return False
    a = pd.DataFrame(tam).to_numpy(float); b = pd.DataFrame(kesik).to_numpy(float)
    return bool(np.allclose(a, b, rtol=1e-9, atol=1e-9, equal_nan=True))


def dene(f, df=df):
    B._ONBELLEK.clear()
    tam = f(df)
    assert isinstance(tam, (pd.Series, pd.DataFrame)) and tam.index.equals(df.index), "çıktı df ile aynı indekste Series/DataFrame olmalı"
    return all(ayni(tam, f(df.iloc[:-k])) for k in KESIMLER), tam


def main():
    # Negatif kontrol: bilerek ileriye bakan fonksiyonlar testten KALMALI (test duyarlı mı?)
    sizinti = [lambda d: d.high.where(d.high == d.high.rolling(11, center=True).max()).ffill(),
               lambda d: d.close.shift(-1), lambda d: B.pivot_tepe(d).bfill()]
    kacan = [i for i, f in enumerate(sizinti) if dene(f)[0]]
    assert not kacan, f"negatif kontrol başarısız: test ileriye bakışı yakalamıyor {kacan}"
    hata = 0; adlar = fonksiyonlar()
    isler = [(ad if len(OZEL.get(ad, [0])) == 1 else f"{ad}[{i}]", f, df) for ad in adlar for i, f in enumerate(OZEL.get(ad, [getattr(B, ad)]))]
    isler += [(f"{ad}@{veri}", f, oku(veri)) for ad, veri, f in EK]
    for ad, f, veri in isler:
            try:
                ok, tam = dene(f, veri)
                x = pd.DataFrame(tam); dolu = int((x.notna() & (x != 0) & (x != False)).any(axis=1).sum())  # noqa: E712
                not_ = f"dolu bar: {dolu}"
            except Exception as e:  # noqa: BLE001
                ok, not_ = False, f"HATA {type(e).__name__}: {e}"
            hata += not ok
            print(f"{'GEÇTİ' if ok else 'KALDI'}  {ad}  ({not_})")
    print(f"\n{len(adlar)} fonksiyon, {len(isler)} çalıştırma × {len(KESIMLER)} kesim, {hata} hata, negatif kontrol (3 sızıntılı fonksiyon) yakalandı -> {'HEPSİ GEÇTİ' if not hata else 'BAŞARISIZ'}")
    return hata


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
