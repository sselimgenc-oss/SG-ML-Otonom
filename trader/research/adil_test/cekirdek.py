"""Adil testin ortak çekirdeği: sabit eşikler, veri yükleme, işlem kaydından ölçüm, istatistik.

Eşikler TEST KOŞULMADAN ÖNCE sabitlendi (PLAN.md). Sonuca bakıp değiştirilmez.
Yalnız numpy/pandas kullanır (scipy gerekmez); rastgele sayı yok, çıktı belirlenimlidir.
"""
from __future__ import annotations
import gzip, hashlib, io, json, math
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
VERI = HERE / "veri"
CIKTI = HERE / "cikti"

# ---- önceden sabitlenen eşikler (PLAN.md) ----
MIN_N = 30            # K2: her dönemde en az işlem
MIN_PF = 1.2          # K3: her dönemde PF alt sınırı (önceki testin ölçütü, aynen)
MALIYET_KAT = 2.0     # K4: maliyet bu kata çıkınca
MIN_PF_STRES = 1.0    #     PF bunun üstünde kalmalı
FDR_Q = 0.10          # K6: Benjamini-Hochberg yanlış keşif oranı (geçenlerin beklenen şans payı en çok %10)
ALFA = 0.05           # "aday" kademesi: iki dönemde ayrı ayrı p < ALFA (düzeltmesiz; beklenen şans sayısı raporlanır)
KESIM_BAR = 300       # K1: ileriye bakma denetiminde sondan kesilen bar
DONEM = {"IC": ("2020-01-01", "2024-01-01"), "DIS": ("2024-01-01", "2100-01-01")}   # [baş, son)


def veri_yukle(ad: str) -> pd.DataFrame:
    """Dondurulmuş seriyi yükler; sha256 MANIFEST ile uyuşmazsa durur. Dizin: UTC, tz'li."""
    man = json.loads((VERI / "MANIFEST.json").read_text(encoding="utf-8"))[ad]
    ham = gzip.decompress((VERI / f"{ad}.csv.gz").read_bytes())
    if hashlib.sha256(ham).hexdigest() != man["sha256"]:
        raise SystemExit(f"VERI BOZUK: {ad} sha256 MANIFEST ile uyuşmuyor. Testi DURDUR, bildir.")
    df = pd.read_csv(io.BytesIO(ham), index_col=0, parse_dates=True)
    assert len(df) == man["bar"]
    return df


def donem_sinir(idx: pd.DatetimeIndex, donem: str) -> tuple[int, int]:
    b, s = DONEM[donem]
    tz = idx.tz
    return int(idx.searchsorted(pd.Timestamp(b, tz=tz))), int(idx.searchsorted(pd.Timestamp(s, tz=tz)))


# ---- Student-t üst kuyruk olasılığı (scipy'siz; düzenlenmiş eksik beta, sürekli kesir) ----
def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300); h = d
    for m in range(1, 500):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
            c = 1.0 + aa / c; c = c if abs(c) > 1e-300 else 1e-300
            de = d * c; h *= de
        if abs(de - 1.0) < 1e-14: break
    return h


def _betai(a: float, b: float, x: float) -> float:
    if x <= 0.0: return 0.0
    if x >= 1.0: return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0): return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_ust_kuyruk(t: float, sd: int) -> float:
    """P(T >= t), T ~ Student-t(sd). Tek yönlü p-değeri."""
    if not np.isfinite(t) or sd < 1: return float("nan")
    p2 = _betai(sd / 2.0, 0.5, sd / (sd + t * t))
    return 0.5 * p2 if t > 0 else 1.0 - 0.5 * p2


# ---- işlem kaydından dönem ölçümü ----
def pf_hesapla(r: np.ndarray) -> float:
    kaz = r[r > 0].sum(); kay = -r[r < 0].sum()
    return float(kaz / kay) if kay > 0 else (float("inf") if kaz > 0 else float("nan"))


def donem_olcum(kayit: list, egri: list, close: np.ndarray, i0: int, i1: int) -> dict:
    """Bir dönemin ölçümü. kayit: [(giris_i, cikis_i, tip, yon, getiri)] ve egri: bar bar sermaye eğrisi (ikisi de motorun yazdığı).

    İşlem ölçüleri (n, kazanma, pf, getiri) işlem kaydından; maliyet düşülmüştür.
    Anlamlılık BAR getirilerinden hesaplanır (teknik kural sınamasında yerleşik yol: Aronson, White):
      bar_log[i] = log(egri[i] / egri[i-1])                    stratejinin bar log getirisi (pozisyon yokken 0)
      poz[i]     = o barda taşınan yön (+1/-1/0; bar içi çıkışta yarım bar)
      arin[i]    = bar_log[i] - poz[i] * mu                    mu = serinin o dönemdeki ortalama bar log getirisi
    Yani her bardan, aynı yönde RASTGELE bir anda pozisyon taşımanın beklenen getirisi çıkarılır; yükselen piyasada
    yalnız long durmak (ya da düşende short) tek başına puan getirmez. Sınama: ortalama(arin) > 0, tek yönlü t (sd = bar-1).
    """
    n = len(kayit); nb = i1 - i0
    mu = float(np.mean(np.log(close[i0:i1] / close[i0 - 1:i1 - 1])))
    bos = {"n": 0, "kazanma": np.nan, "pf": np.nan, "getiri": 0.0, "arin_toplam": 0.0, "t_arin": np.nan, "p_arin": np.nan,
           "piyasada": 0.0, "long_pay": np.nan, "mu_bar": mu, "bar": nb}
    if n == 0: return bos
    assert len(egri) == nb, (len(egri), nb)
    r = np.array([k[4] for k in kayit], float)
    poz = np.zeros(nb)
    for gi, ci, tip, yon, _ in kayit:                      # giriş barın açılışında: giriş barı tam taşınır
        poz[gi - i0:ci - i0] += yon                        # çıkış barı: açılışta çıkış = 0, bar içi = 0,5, kapanış = 1
        if tip != "A": poz[ci - i0] += yon * (0.5 if tip == "I" else 1.0)
    e = np.maximum(np.array(egri, float), 1e-12)
    bar_log = np.diff(np.log(np.concatenate([[1.0], e])))
    arin = bar_log - poz * mu
    sd = float(arin.std(ddof=1))
    t = float(arin.mean() / (sd / math.sqrt(nb))) if sd > 0 else float("nan")
    return {"n": n, "kazanma": float((r > 0).mean()), "pf": pf_hesapla(r), "getiri": float(np.prod(1 + r) - 1),
            "arin_toplam": float(arin.sum()), "t_arin": t, "p_arin": t_ust_kuyruk(t, nb - 1),
            "piyasada": float(np.abs(poz).sum() / nb), "long_pay": float((np.array([k[3] for k in kayit]) > 0).mean()),
            "mu_bar": mu, "bar": nb}


def imza(*kayitlar: list) -> str:
    """İşlem dizisinin parmak izi (giriş barı, çıkış barı, tip, yön). Aynı imza = birebir aynı işlemler."""
    h = hashlib.sha1()
    for k in kayitlar:
        h.update(repr([(int(a), int(b), c, int(d)) for a, b, c, d, _ in k]).encode()); h.update(b"|")
    return h.hexdigest()[:16]


def bh_kabul(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg: yanlış keşif oranı q iken kabul edilen testlerin maskesi. NaN p reddedilir."""
    p = np.asarray(p, float); m = len(p); ok = np.zeros(m, bool)
    if m == 0: return ok
    pp = np.where(np.isnan(p), 1.0, p); sira = np.argsort(pp, kind="stable")
    esik = q * np.arange(1, m + 1) / m
    gecen = np.nonzero(pp[sira] <= esik)[0]
    if len(gecen): ok[sira[: gecen.max() + 1]] = True
    return ok
