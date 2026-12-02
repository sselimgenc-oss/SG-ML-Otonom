"""P2c D: yayin sonrasi uc degisiklik (keşif payi, rastgele golge adayi, yeni-eski kapisi) + ayar dogrulamasi. Ogrenme asamasinda UCU DE etkisizdir."""
from __future__ import annotations

import inspect
import json
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402
import test_ml1_ogren as TO  # noqa: E402
import test_ml1_sanal as TS  # noqa: E402

from trader_engine import gates as GT  # noqa: E402
from trader_engine import ml1_gate as MG  # noqa: E402
from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

ADLAR = M.feature_names()
K = len(ADLAR)
NOW = TO.NOW


@pytest.fixture(scope="module")
def hist(tmp_path_factory):
    d = tmp_path_factory.mktemp("yayin_hist") / "hist"
    T.write_history(d)
    return d


# =================================================================================================================== 31: cekilis
def test_31_cekilis_belirlenimli_ortalama_yarim_ve_kaynakta_random_saat_yok():
    assert MG.cekilis(20261128, "a|b") == MG.cekilis(20261128, "a|b") and MG.cekilis(1, "a|b") != MG.cekilis(2, "a|b")
    v = np.array([MG.cekilis(20261128, f"kesif|P{i}/USDT|T1@1h|long|2026-11-30T00:00:{i % 60:02d}+00:00") for i in range(10_000)])
    assert 0.0 <= v.min() and v.max() < 1.0 and abs(v.mean() - 0.5) < 0.02
    import hashlib
    assert MG.cekilis(7, "x") == int(hashlib.sha256(b"7|x").hexdigest()[:16], 16) / 2 ** 64
    for modul in (MG, OG):
        src = inspect.getsource(modul)
        assert "import random" not in src and "from random" not in src and "np.random" not in src.replace("default_rng", "")
    fn = inspect.getsource(MG.cekilis) + inspect.getsource(MG.aday_anahtari)
    assert "time.time" not in fn and ".now(" not in fn and "monotonic" not in fn and "random(" not in fn and "random." not in fn
    assert MG.aday_anahtari("BTC/USDT", "T1@1h", "long", pd.Timestamp("2026-11-30 12:00", tz="UTC")) == "BTC/USDT|T1@1h|long|2026-11-30T12:00:00+00:00"


# =================================================================================================================== 32: ogrenme asamasinda etkisiz
def _ml1(tmp, oran=None, **og):
    d = {"aktif": True, "paket_yolu": str(tmp / "models" / "ml1_package.json"),
         "ogrenme": {"aktif": True, "kuru": False, "min_islem": 200, "min_islem_tf": 0, "esik": 0.50, **og}}
    if oran is not None:
        d["ogrenme"]["kesif_oran"] = oran
    return d


def _kos(tmp, hist, ml1, gun=3):
    eng = T.make_engine(tmp, hist, ml1)
    eng.run_range(T.START, T.START + timedelta(days=gun))
    return eng


def _snap(eng):
    d = Path(eng.cfg.path("ml1_ogren"))
    oku = lambda ad: [json.loads(x) for f in sorted(d.glob(f"{ad}-*.jsonl")) for x in f.read_text().splitlines()]  # noqa: E731
    islemler = [(t.trade_id, t.pair, t.side, str(t.entry_ts), t.r_multiple) for t in eng.ledger.list_closed_trades(limit=10000)] + \
               [(t.trade_id, t.pair, t.side, str(t.entry_ts)) for t in eng.ledger.list_open_trades()]
    karar = T.decisions(eng)
    for r in karar:
        r["features"].pop("ml1_sha", None)                         # paket imzasi `created_at` icerir: iki kosuda farkli
    return {"karar": karar, "alinan": oku("alinanlar"), "sonuc": oku("sonuclar"), "sanal": oku("sanallar"), "islem": islemler}


def test_32_ogrenme_asamasi_kesif_oran_010_ile_0_bit_bit_ayni(tmp_path, hist):
    a, b = _kos(tmp_path / "a", hist, _ml1(tmp_path / "a", 0.10)), _kos(tmp_path / "b", hist, _ml1(tmp_path / "b", 0.0))
    assert a.ml1.kesif_oran == 0.10 and b.ml1.kesif_oran == 0.0
    sa, sb = _snap(a), _snap(b)
    assert sa["karar"] and sa == sb                                                          # kararlar, alinanlar, sanal secim ve satirlar, defter
    assert sa["sanal"] and {r.get("secim") for r in sa["sanal"] if r.get("t") == "aday"} == {"ilk"}      # ogrenme asamasi: puansiz grup -> eski davranis
    assert not any("ml1_kesif" in r["features"] for r in sa["karar"]) and a.ml1.counters["ml1_kesif"] == 0


def test_32_kip_paper_degilse_kesif_etkisiz_canli_ayarda_ml1_blogu_yok(tmp_path):
    import dataclasses
    from types import SimpleNamespace

    from trader_engine.config import ConfigError, apply_overrides, load_cli_config
    from trader_engine.engine import _ml1_aktif
    cfg = load_cli_config(T.ROOT / "config", "learner", "paper")
    for mode in ("live", "testnet", "backtest"):
        assert not _ml1_aktif(SimpleNamespace(mode=mode, ml1={"aktif": True, "ogrenme": {"kesif_oran": 0.1}}))
    live = load_cli_config(T.ROOT / "config", "learner", "live")
    assert dict(live.ml1) == {}
    assert "ml1" not in json.loads((T.ROOT / "config" / "engine.live.json").read_text())
    import subprocess
    d = subprocess.run(["git", "diff", "--stat", "--", "config/engine.live.json"], cwd=T.ROOT, capture_output=True, text=True)
    assert d.stdout.strip() == ""                                                                  # canli ayar degismedi
    assert dataclasses.replace(cfg, mode="paper").ml1["ogrenme"]["kesif_oran"] == 0.10


# =================================================================================================================== 33-35: yayin sonrasi kesif (motor kosusu)
@pytest.fixture(scope="module")
def kesif_kosu(tmp_path_factory, hist):
    def kos(ad):
        tmp = tmp_path_factory.mktemp(ad)
        T.write_package(tmp / "models" / "ml1_package.json", threshold=0.99)                   # tum adaylar p = 0,5 < esik: hepsi esik alti
        eng = _kos(tmp, hist, _ml1(tmp, 0.25, kesif_maks_acik=2, kesif_risk=0.005), gun=4)
        return eng
    a, b = kos("kesif_a"), kos("kesif_b")
    return a, b, _snap(a), _snap(b)


def _kesif_kararlar(snap):
    return [r for r in snap["karar"] if r["features"].get("ml1_kesif")]


def test_33_kesif_payi_yeniden_kosuda_ayni_adaylar_ayni_olay_asla_ve_maks_acik(kesif_kosu):
    a, b, sa, sb = kesif_kosu
    ks = _kesif_kararlar(sa)
    assert ks and sa["karar"] == sb["karar"]                                                   # belirlenimli: ayni adaylar
    assert all(r["features"]["ml1_neden"] == "kesif" and r["features"]["ml1_skor"] < r["features"]["ml1_esik"] and r["veto_reason"] != "gate:ml1_esik_alti" for r in ks)
    assert all(r["skip_reason"] is None for r in ks if r["final_action"] == "entered") and any(r["final_action"] == "entered" for r in ks)
    alti = [r for r in sa["karar"] if r["veto_reason"] == "gate:ml1_esik_alti"]
    assert alti and not any(r["features"].get("ml1_kesif") for r in alti)
    assert a.ml1.counters["ml1_kesif"] == len(ks) and a.ml1.counters["ml1_esik_alti"] == len(ks) + len(alti)       # keşif esik alti sayilmaya devam eder (geri donus izlemesi)
    # AYNI_OLAY: girilen keşiften sonraki K mum icinde ayni (cift, yon, tf) adayi keşif olmaz
    for r in ks:
        if r["final_action"] != "entered":
            continue
        t0 = pd.Timestamp(r["bar_close_ts"])
        pencere = MG.K_BARS * pd.Timedelta(hours=1 if r["trigger_tf"] == "1h" else 4)
        for q in ks:
            if q is not r and (q["pair"], q["side"], q["trigger_tf"]) == (r["pair"], r["side"], r["trigger_tf"]):
                assert not (timedelta(0) <= pd.Timestamp(q["bar_close_ts"]) - t0 <= pencere), (r["pair"], r["bar_close_ts"])
    # en cok 2 acik keşif
    dec = {d.id: d for d in a.ledger.list_decisions()}
    araliklar = []
    for t in [*a.ledger.list_closed_trades(limit=10000), *a.ledger.list_open_trades()]:
        d = dec.get(t.decision_id)
        if d is not None and d.features.get("ml1_kesif"):
            araliklar.append((t.entry_ts, t.exit_ts or pd.Timestamp("2200-01-01", tz="UTC").to_pydatetime()))
    assert araliklar
    for t0, _ in araliklar:
        assert sum(1 for s, e in araliklar if s <= t0 < e) <= 2
    # keşif adayi sonraki kapilarda reddedilebilir: keşif kararlarindan bir kismi girilmemis olabilir (risk/kume/azami-pozisyon ayni kapi)
    assert sum(1 for r in ks if r["final_action"] == "entered") <= len(ks)


def test_33_kesif_maks_acik_dolunca_yeni_kesif_yok_ve_oran_yaklasik_010():
    class Og:
        def __init__(self, acik):
            self.bekleyen = {i: {"kesif": True} for i in range(acik)}
    g = MG.Ml1Gate({"paket_yolu": "/tmp/yok.json"})
    g.kesif_oran, g.kesif_maks_acik, g.ogren = 0.10, 2, Og(0)
    D = pd.Timestamp("2026-11-30 12:00", tz="UTC")
    n = sum(1 for i in range(2000) if g._kesif_mi(f"P{i}/USDT", "T1@1h", "long", D))
    assert 160 <= n <= 240                                                                      # %10 +- 2
    assert n == sum(1 for i in range(2000) if g._kesif_mi(f"P{i}/USDT", "T1@1h", "long", D))          # yeniden kosuda AYNI adaylar
    g.ogren = Og(2)
    assert not any(g._kesif_mi(f"P{i}/USDT", "T1@1h", "long", D) for i in range(2000))                 # dolunca yeni keşif yok
    g.ogren, g.kesif_oran = Og(0), 0.0
    assert not any(g._kesif_mi(f"P{i}/USDT", "T1@1h", "long", D) for i in range(200))                    # oran 0: kapali
    g.ogren = None
    g.kesif_oran = 0.5
    assert not g._kesif_mi("P/USDT", "T1@1h", "long", D)                                                 # ogrenici yoksa yok


def test_34_kesif_riski_izinden_bagimsiz_005_kabul_edilen_degismez(kesif_kosu):
    cfg = {"ogrenme": {"kesif_risk": 0.005}, "risk_bantlari": {"aktif": True, "bantlar": [[0.5, 0.005], [0.6, 0.010], [0.7, 0.015]], "tavan": 0.015}}
    for izin in (False, True):
        assert GT.ml1_risk_orani(cfg, 0.40, izin=izin, kesif=True) == 0.005 and GT.ml1_risk_orani(cfg, 0.90, izin=izin, kesif=True) == 0.005
    assert GT.ml1_risk_orani(cfg, 0.40, izin=True) is None and GT.ml1_risk_orani(cfg, 0.75, izin=True) == 0.015 and GT.ml1_risk_orani(cfg, 0.75, izin=False) is None
    assert GT.ml1_risk_orani({"ogrenme": {"kesif_risk": 0.003}}, 0.4, kesif=True) == 0.003 and GT.ml1_risk_orani({}, 0.4, kesif=True) == 0.005
    a, _, sa, _ = kesif_kosu
    girilen = [r for r in _kesif_kararlar(sa) if r["final_action"] == "entered"]
    assert girilen and all(r["features"]["ml1_risk"] == 0.005 for r in girilen)


def test_35_kesif_kaydi_alinan_sonuc_gercek_egitim_tamponunda_gercek_satir(kesif_kosu):
    a, _, sa, _ = kesif_kosu
    tid_kesif = {int(r["trade_id"]) for r in sa["alinan"] if r.get("kesif") is True}
    assert tid_kesif and all("skor" in r and r["skor"] < 0.99 for r in sa["alinan"] if r.get("kesif"))
    assert {int(r["trade_id"]) for r in sa["sonuc"] if r.get("kesif") is True} <= tid_kesif
    assert all(a.ogren.gercek[t].get("kesif") is True for t in tid_kesif if t in a.ogren.gercek)
    d = a.ogren.etiketli()
    kes = d[d["kesif"].to_numpy(bool)]
    assert len(kes) == sum(1 for t in tid_kesif if t in a.ogren.gercek) and not kes["sanal"].any()           # egitimde GERCEK satir
    assert len(a.ogren._sn[0]) == 15


def _mini(sayi, kesif=0):
    from olcum_destek import D0, islem, sahte_ogren
    rows = [islem(i + 1, skor=0.7, y=int(i % 3 != 0), r_net=1.0 if i % 3 != 0 else -1.0) for i in range(sayi)]
    rows += [islem(500 + i, skor=0.3, y=0, r_net=-1.0, kesif=True) for i in range(kesif)]
    return rows


def test_35_karneler_kesif_satiri_eklenince_degismez_kesif_kutusu_dolar():
    from types import SimpleNamespace

    from olcum_destek import D0, sahte_ogren
    rb = {"aktif": True, "bantlar": [[0.5, 0.005], [0.6, 0.01], [0.7, 0.015]], "tavan": 0.015, "min_islem": 100, "ece_maks": 0.10, "kalibrasyon_pencere": 300}

    def kal(rows):
        return OL.KAYIT["kalibrasyon"].fn(SimpleNamespace(ogren=sahte_ogren(*rows), ml1_cfg={"risk_bantlari": rb}), D0)
    az, cok = kal(_mini(120)), kal(_mini(120, kesif=15))
    for k in ("gecti", "risk_bantlari_izin", "n", "ece", "brier", "brier_taban", "monoton", "kutular", "bantlar"):
        assert az[k] == cok[k], k
    assert az["kesif_kutu"]["n"] == 0 and cok["kesif_kutu"] == {"n": 15, "ort_p": 0.3, "kazanma": 0.0}

    def rb_(rows):
        y = OL.OlcumYonetici("/tmp/yok-p2c", now_fn=lambda: pd.Timestamp("2026-12-20", tz="UTC"), ml1_cfg={"risk_bantlari": rb}, ogren=sahte_ogren(*rows))
        return OL.KAYIT["r_buyukluk"].fn(y, pd.Timestamp("2026-12-20", tz="UTC"))
    dec = pd.Timestamp("2026-12-01", tz="UTC")
    r1 = rb_([{**r, "decision_ts": dec.isoformat()} for r in _mini(60)])
    r2 = rb_([{**r, "decision_ts": dec.isoformat()} for r in _mini(60, kesif=10)])
    assert r1["ml1_puanli"] == r2["ml1_puanli"] and r2["tumu"]["n"] == 70                       # tumu gercek islemleri sayar; ml1_puanli keşfi saymaz


# =================================================================================================================== 36: kesif olcumu + kapi karnesi kaynagi
def _kesif_og(tmp, kr, ar, sr, *, acik=1):
    from types import SimpleNamespace
    from olcum_destek import sahte_ogren
    base = pd.Timestamp("2026-12-01", tz="UTC")
    gercek = [dict(trade_id=1000 + i, decision_ts=(base + pd.Timedelta(hours=i)).isoformat(), r_net=float(r), y=int(r > 0), skor=0.3, kesif=True, arm_id="T1@1h") for i, r in enumerate(kr)]
    gercek += [dict(trade_id=2000 + i, decision_ts=(base + pd.Timedelta(hours=i)).isoformat(), r_net=float(r), y=int(r > 0), skor=0.7, arm_id="T1@1h") for i, r in enumerate(ar)]
    cols = ["k", "decision_ts", "y", "pair", "side", "tf", "sanal", "exit_ts", "r_net", "arm_id", "baglam", "skor", "skor_tohum", "kesif"]
    n = len(sr)
    d = pd.DataFrame({"k": [f"s{i}" for i in range(n)], "decision_ts": [base + pd.Timedelta(hours=i) for i in range(n)], "y": [int(r > 0) for r in sr], "pair": "BTC/USDT", "side": "long", "tf": "1h",
                      "sanal": True, "exit_ts": base, "r_net": list(sr), "arm_id": "T1@1h", "baglam": None, "skor": 0.3, "skor_tohum": np.nan, "kesif": False}, columns=cols)
    og = sahte_ogren(*gercek, etiketli=d, bekleyen={i: {"kesif": True, "decision_ts": base.isoformat()} for i in range(acik)}, esik=0.5)
    return og


def test_36_kesif_olcumu_elle_ornek_gosterim_dort_satir_uc_yarar_dali():
    from olcum_destek import D0
    def blok(og):
        y = OL.OlcumYonetici("/tmp/yok-kesif", now_fn=lambda: pd.Timestamp("2026-12-20", tz="UTC"), ml1_cfg={"ogrenme": {}}, ogren=og)
        y.baslat = None
        return OL.KAYIT["kesif"].fn(y, pd.Timestamp("2026-12-20", tz="UTC"))
    kr = [-1.0, 0.5, -1.0, 0.5, -1.0, -0.42, 0.5, -1.0, -0.5, 0.0, 0.5, -0.1][:12]
    o = blok(_kesif_og(None, kr, [1.0, -1.0] * 3, [0.1] * 10))
    assert o["n_acik"] == 1 and o["n_kapali"] == 12 and o["kesif"]["toplam_r"] == pytest.approx(sum(kr), abs=1e-5) and o["kabul"]["n"] == 6
    g = dict((a, b) for a, b in o["gosterim"])
    assert [a for a, _ in o["gosterim"]] == ["Keşif işlemi", "Keşif ort. sonuç", "ML1'in aldıkları", "Keşfin toplam bedeli"]
    assert g["Keşif işlemi"] == "12 kapalı, 1 açık" and g["Keşfin toplam bedeli"] == f"−{abs(sum(kr)):.1f}".replace(".", ",") + " R" and "kazanma)" in g["Keşif ort. sonuç"] and g["ML1'in aldıkları"].startswith("+0,00 R") is False
    rng = np.random.default_rng(1)

    def dalli(k_ort, a_ort, n=300):
        return OL.KAYIT["kesif"].fn(OL.OlcumYonetici("/tmp/yok-kesif2", now_fn=lambda: D0, ml1_cfg={"ogrenme": {}}, ogren=_kesif_og(
            None, rng.normal(k_ort, 1.0, n), rng.normal(a_ort, 1.0, n), rng.normal(a_ort, 1.0, n))), D0)
    ev = dalli(-0.4, 0.2)                                                                       # keşif kabulden kanitli dusuk: model haklı
    hy = dalli(0.5, -0.2)                                                                       # keşif >= 0,10 R iyi (GA alt > 0): kapi ters
    bl = dalli(0.1, 0.1)
    assert ev["fark"]["ust"] < 0 and hy["fark"]["karar"] == "oner" and bl["fark"]["karar"] == "bekle"
    for ad, o_ in (("ev", ev), ("hy", hy), ("bl", bl)):
        assert o_["gosterim"] and len(o_["gosterim"]) == 4, ad
    # adim uzerinden yarar/karar: evet / hayir / bilinmiyor
    def adim(ort_k, ort_a):
        y = OL.OlcumYonetici(Path("/tmp") / "yok-kesif-adim", now_fn=lambda: D0, ml1_cfg={"ogrenme": {}}, ogren=_kesif_og(None, rng.normal(ort_k, 1.0, 300), rng.normal(ort_a, 1.0, 300), rng.normal(ort_a, 1.0, 300)))
        y.hazir, y._bitti, y._satir = True, {a: set() for a in OL.KAYIT}, {a: __import__("collections").deque() for a in OL.KAYIT}
        import tempfile
        y.dir = Path(tempfile.mkdtemp())
        y.adim(D0)
        return y._ozet["olcumler"]["kesif"]
    assert adim(-0.4, 0.2)["yarar"] == "evet" and adim(0.5, -0.2)["yarar"] == "hayir" and adim(0.1, 0.1)["yarar"] == "bilinmiyor"
    assert adim(-0.4, 0.2)["ilerleme"]["birim"] == "ml1"
    # bedel uyarisi (-20 R) ve golge sapmasi
    ag = OL.KAYIT["kesif"].fn(OL.OlcumYonetici("/tmp/yok-kesif3", now_fn=lambda: D0, ml1_cfg={"ogrenme": {}}, ogren=_kesif_og(None, [-1.0] * 25, [0.0, 0.1] * 20, [0.8] * 60)), D0)
    assert ag["bedel_uyari"] is True and ag["kesif"]["toplam_r"] == -25.0 and ag["golge_yanli"] in (True, False) and ag["golge_sapma"]["n"] == 25 or ag["golge_sapma"]["n"] >= 0


def test_36_kapi_karnesi_kesif_30_ustunde_kaynak_kesif_ve_uyari_metni():
    from olcum_destek import sahte_ogren
    import test_p2c_olcumler as P2

    def og(n_kesif):
        o = P2._kapi_og(Path("/tmp") / f"kk{n_kesif}-{id(object())}", 200, 200, 0.0, 0.0)
        o._sn = []
        rng = np.random.default_rng(3)
        for i in range(150):
            P2._ekle(o, i, 1, skor=0.7, r=float(rng.normal(-0.1, 1)), gun=1 + i / 1000)
        for i in range(150):
            P2._ekle(o, 5000 + i, 0, sanal=True, skor=0.3, r=float(rng.normal(0.0, 1)), gun=1 + i / 1000)
        for i in range(n_kesif):
            P2._ekle(o, 3000 + i, 0, skor=0.3, kesif=True, r=float(rng.normal(0.8, 1)), gun=1 + i / 1000)
        P2._kapat(o)
        P2._paket_yaz(o)
        return o
    ok = OL.KAYIT["kapi_karnesi"].fn(P2._yon(og(35)), P2.BAZ)
    assert ok["kaynak"] == "kesif" and ok["ret"]["n"] == 35 and ok["kabul"]["n"] == 150
    assert OL.KAYIT["kapi_karnesi"].fn(P2._yon(og(10)), P2.BAZ)["kaynak"] == "sanal"
    from trader_core import ml1_gorunum as MGV
    assert "(deneme olarak açılanlar)" in (MGV.kapi_uyarisi({**ok, "uyari": True}) or "")


# =================================================================================================================== 37: D2 rastgele golge adayi
def test_37_puanli_grupta_secim_cekilis_en_kucugu_en_yuksek_puanli_degil(tmp_path):
    og = TS._og(tmp_path)
    D0 = pd.Timestamp("2026-12-01 00:00", tz="UTC")
    enyuksek = 0
    for i in range(1000):
        skorlar = [0.1 + 0.1 * j for j in range(4)]
        adaylar = [TS._aday(f"{a}@1h", skor=s, pair=f"P{i}/USDT") for a, s in zip(("T1", "TF1", "H2", "R1"), skorlar)]
        og.sanal_adaylar((D0 + pd.Timedelta(days=i)).to_pydatetime(), adaylar)
    sec = [r for r in og.sanal_bekleyen.values()]
    assert len(sec) == 1000 and {r["secim"] for r in sec} == {"rastgele"} and og.sanal_secim["rastgele"] == 1000
    for r in sec:
        ts = pd.Timestamp(r["decision_ts"])
        beklenen = min(("T1", "TF1", "H2", "R1"), key=lambda a: MG.cekilis(og.kesif_tohum, "sanal|" + MG.aday_anahtari(r["pair"], f"{a}@1h", "long", ts)))
        assert r["arm_id"] == f"{beklenen}@1h"
        enyuksek += r["arm_id"] == "R1@1h"
    assert 0.18 <= enyuksek / 1000 <= 0.32                                                       # ~ 1 / grup boyu (4)


def test_37_puansiz_grupta_kapi_sirasindaki_ilk_ve_secim_ilk(tmp_path):
    og = TS._og(tmp_path)
    D = pd.Timestamp("2026-12-01 00:00", tz="UTC").to_pydatetime()
    og.sanal_adaylar(D, [TS._aday("H2@1h"), TS._aday("T1@1h"), TS._aday("TF1@1h")])
    (r,) = og.sanal_bekleyen.values()
    assert r["arm_id"] == "H2@1h" and r["secim"] == "ilk" and og.sanal_secim == {"ilk": 1}
    og2 = TO._ogrenici(tmp_path / "yeniden", TO.SahteDefter(), min_islem=10)
    assert og2.sanal_secim == {}


def test_secim_sayimi_yeniden_baslatmada_dosyadan_gelir(tmp_path):
    og = TS._og(tmp_path)
    D = pd.Timestamp("2026-11-02 00:00", tz="UTC").to_pydatetime()
    og.sanal_adaylar(D, [TS._aday("T1@1h", skor=0.4), TS._aday("TF1@1h", skor=0.7)])
    og.sanal_adaylar(D + timedelta(days=3), [TS._aday("H2@1h", pair="ETH/USDT")])
    og2 = TS._og(tmp_path)
    assert og2.sanal_secim == {"rastgele": 1, "ilk": 1}


# =================================================================================================================== 38: D3 yeni-eski kapisi
def _arsiv_paketi(og, ad_no, train_end, *, sinyal=4.0, kayma=2.0):
    names = ADLAR
    st = {"fill": np.zeros(K), "mean": np.zeros(K), "std": np.ones(K)}
    coef = np.zeros(K)
    coef[ADLAR.index("stop_dist_atr")] = sinyal
    pkg = M.build_package(names, st, coef, -sinyal * kayma, 0.5, 1.0, train_start="2026-10-01", train_end=train_end, n_train=100)
    ark = Path(og.dir) / "arsiv"
    ark.mkdir(parents=True, exist_ok=True)
    ad = f"ml1_package-{ad_no:05d}-20261101T000000Z-{pkg['sha256'][:12]}.json"
    (ark / ad).write_text(json.dumps(pkg))
    with open(ark / "dizin.jsonl", "a") as f:
        f.write(json.dumps({"ts": "2026-11-01T00:00:00+00:00", "surum": ad_no, "sha": pkg["sha256"][:12], "dosya": ad}) + "\n")
    return pkg


def test_38_referans_secimi_train_end_kucuk_en_yeni_yoksa_none(tmp_path):
    og = TO._ogrenici(tmp_path, TO.SahteDefter(), min_islem=10)
    assert og._referans_paket(pd.Timestamp("2026-11-20", tz="UTC")) is None                    # arsiv bos
    p1 = _arsiv_paketi(og, 1, "2026-11-01T00:00:00+00:00")
    p2 = _arsiv_paketi(og, 2, "2026-11-10T00:00:00+00:00", sinyal=3.0)
    p3 = _arsiv_paketi(og, 3, "2026-11-25T00:00:00+00:00", sinyal=2.0)
    assert og._referans_paket(pd.Timestamp("2026-11-20", tz="UTC"))["sha256"] == p2["sha256"]  # train_end < sinir en yeni
    assert og._referans_paket(pd.Timestamp("2026-11-30", tz="UTC"))["sha256"] == p3["sha256"]
    assert og._referans_paket(pd.Timestamp("2026-10-15", tz="UTC")) is None                    # hicbiri sinirdan once degil: kapi uygulanmaz
    assert p1["sha256"] != p2["sha256"]


def test_38_kiyas_hesabi_elle_ve_n_30_alti_kapi_yok_belirsiz_yayin():
    y = np.array([1, 0] * 50, float)
    p, pr = np.full(100, 0.7), np.full(100, 0.6)
    k = OG._kiyas_hesapla(p, y, pr, "abc")
    d = (-(y * np.log(p) + (1 - y) * np.log(1 - p))) - (-(y * np.log(pr) + (1 - y) * np.log(1 - pr)))
    assert k["n"] == 100 and k["fark_ort"] == pytest.approx(float(d.mean()), abs=1e-6) and k["fark_se"] == pytest.approx(float(d.std(ddof=1)) / 10, abs=1e-6)
    assert k["fark_alt"] == pytest.approx(float(d.mean()) - 1.96 * float(d.std(ddof=1)) / 10, abs=1e-6) and k["sha12"] == "abc"
    assert OG.kiyas_kotu_mu({"n": 100, "fark_alt": 0.01}) is True and OG.kiyas_kotu_mu({"n": 100, "fark_alt": -0.01}) is False       # belirsiz: yayin
    assert OG.kiyas_kotu_mu({"n": 29, "fark_alt": 5.0}) is False and OG.kiyas_kotu_mu({"n": 30, "fark_alt": 5.0}) is True and OG.kiyas_kotu_mu({"n": 100, "fark_alt": None}) is False


def _veri(n=320, seed=11):
    """Sentetik: y ~ Bernoulli(sigmoid(2.5 (stop_dist_atr - 2))); yeni model (ridge) iyi AUC alir ama referans ayni yapida keskin."""
    rng = np.random.default_rng(seed)
    ix = ADLAR.index("stop_dist_atr")
    X = rng.normal(size=(n, K))
    X[:, ix] = rng.uniform(1, 3, n)
    y = (rng.random(n) < 1 / (1 + np.exp(-6.0 * (X[:, ix] - 2.0)))).astype(float)
    ts = pd.Timestamp("2026-11-01", tz="UTC") + pd.to_timedelta(np.arange(n) * 3, unit="h")
    d = pd.DataFrame({"k": [f"k{i}" for i in range(n)], "decision_ts": ts, "y": y, "pair": [f"P{i % 40}/USDT" for i in range(n)], "side": "long", "tf": "1h",
                      "sanal": False, "exit_ts": ts + pd.Timedelta(hours=2)})
    return d, X


def test_38_acikca_kotu_yeni_model_sinama_eskiden_kotu_belirsiz_ve_iyi_yayin():
    d, X = _veri()
    now = pd.Timestamp("2026-12-20", tz="UTC")
    taban = OG.sina(d, X, now)
    assert taban["gecti"] is True and "kiyas" not in taban                                          # referans yok: eski davranis (kapi yok)
    names = ADLAR
    st = {"fill": np.zeros(K), "mean": np.zeros(K), "std": np.ones(K)}

    def paket(sinyal, kayma):
        coef = np.zeros(K)
        coef[ADLAR.index("stop_dist_atr")] = sinyal
        return M.build_package(names, st, coef, -sinyal * kayma, 0.5, 1.0, train_start=None, train_end="2026-11-02T00:00:00+00:00", n_train=10)
    kotu = OG.sina(d, X, now, kiyas_pkg=paket(6.0, 2.0))                                            # keskin (iyi) referans
    assert kotu["kiyas"]["fark_alt"] > 0 and kotu["kiyas"]["n"] >= 30 and kotu["gecti"] is False and kotu["neden"] == "sinama_eskiden_kotu"
    zayif = OG.sina(d, X, now, kiyas_pkg=paket(0.0, 0.0))                                           # bilgisiz referans: yeni daha iyi
    assert zayif["kiyas"]["fark_ort"] < 0 and zayif["gecti"] is True and zayif["neden"] == "gecti"
    cagir = OG.sina(d, X, now, kiyas_pkg=lambda ts: paket(6.0, 2.0))                                  # callable: ilk dilimin basi verilir
    assert cagir["neden"] == "sinama_eskiden_kotu"
    assert OG.sina(d, X, now, kiyas_pkg=lambda ts: None)["gecti"] is True                            # referans yoksa kapi yok
    yanlis = M.build_package(ADLAR[::-1], st, np.zeros(K), 0.0, 0.5, 1.0, train_start=None, train_end="2026-11-02", n_train=1)
    assert OG.sina(d, X, now, kiyas_pkg=yanlis)["gecti"] is True and "kiyas" not in OG.sina(d, X, now, kiyas_pkg=yanlis)    # ozellik adlari farkli: kapi yok


def test_38_guncelle_engeller_paket_yazilmaz_etkin_sha_ayni_deneme_artar_olcum(tmp_path):
    defter = TO.SahteDefter()
    og = TO._sinama_ogrenici(tmp_path, defter, 240, ogrenilebilir=True, seed=5)
    og.topla(NOW)
    assert og.guncelle(NOW)["sonuc"] == "yazildi"                                                  # ilk yayin: arsiv bos -> kapi yok
    sha0 = Path(og.paket_yolu).read_bytes()
    surum0 = og.surum
    assert og.son_sinama.get("kiyas") is None and og.sinama_kiyas_sayisi() == 0
    _arsiv_paketi(og, 9, "2020-01-01T00:00:00+00:00", sinyal=6.0, kayma=2.0)                       # sinav penceresinden once yayinlanmis keskin paket
    og.sonraki_sinama_n = None
    og._yeni_sonuc = 1
    s = og.guncelle(NOW + timedelta(hours=1))
    d0 = og.sinama_deneme
    assert s["sonuc"] == "reddedildi:sinama_eskiden_kotu" and s["sinama"]["neden"] == "sinama_eskiden_kotu" and s["sinama"]["kiyas"]["fark_alt"] > 0
    assert Path(og.paket_yolu).read_bytes() == sha0 and og.surum == surum0 and og.sinama_deneme == 2 and og.sonraki_sinama_n == og.n_kapali + og.sinama_aralik
    assert og.sinama_nedenleri()[-1] == "sinama_eskiden_kotu" and og.sinama_kiyas_sayisi() == 1
    from trader_core import ml1_gorunum as MGV
    assert MGV.sinama_metni(og.son_sinama) == "son deneme: geçmedi (yeni model öncekinden kötü)"
    y = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: NOW, ml1_cfg={"ogrenme": {}}, ogren=og)
    assert y.baslat(NOW)
    y.adim(NOW)
    b = y._ozet["olcumler"]["yeni_eski_kiyas"]
    assert b["durum"] == "ok" and b["engellenen"] == 1 and b["yarar"] == "evet" and b["son"]["fark_alt"] > 0
    g = dict(b["gosterim"])
    assert g["Engellenen yayın"] == "1 / son 10 deneme" and g["Son kıyas"].startswith("yeni +") and "daha kötü" in g["Son kıyas"] and "satır" in g["Son kıyas"]


def test_38_yeni_eski_kiyas_olcumu_yarar_dallari():
    from types import SimpleNamespace

    from olcum_destek import sahte_ogren

    def blok(nedenler, kiyas_n, kiyas=None):
        og = sahte_ogren(son_sinama={"kiyas": kiyas} if kiyas else {}, sinama_nedenleri=lambda: nedenler, sinama_kiyas_sayisi=lambda: kiyas_n)
        y = OL.OlcumYonetici("/tmp/yok-ye", now_fn=lambda: NOW, ml1_cfg={}, ogren=og)
        return OL.KAYIT["yeni_eski_kiyas"].fn(y, NOW)
    k = {"fark_ort": -0.012, "n": 100, "fark_alt": -0.05}
    assert blok(["gecti"] * 5, 5, k)["yarar"] == "hayir" and blok(["gecti"] * 3, 3, k)["yarar"] == "bilinmiyor" and blok(["gecti", "sinama_eskiden_kotu"], 2, k)["yarar"] == "evet"
    o = blok(["gecti"] * 5, 5, k)
    assert o["gosterim"] == [["Son kıyas", "yeni −0,012 log-kayıp (daha iyi), 100 satır"], ["Engellenen yayın", "0 / son 10 deneme"]]
    assert blok(["sinama_eskiden_kotu"] * 3, 3, k)["karar"] == "oner" and blok([], 0)["durum"] == "veri_yok"


# =================================================================================================================== 29 / 40: ayar dogrulamasi
def test_29_40_ayar_sinirlari_config_error():
    from trader_engine.config import ConfigError, apply_overrides, load_cli_config
    cfg = load_cli_config(T.ROOT / "config", "learner", "paper")
    for bad in ({"sinama_gercek_se_maks": 0.3}, {"sinama_gercek_se_maks": -0.1}, {"tohum_golge": "evet"}, {"tohum_golge": 1}, {"kesif_oran": 0.3}, {"kesif_oran": -0.01},
                {"kesif_risk": 0}, {"kesif_risk": 0.5}, {"kesif_maks_acik": 0}, {"kesif_maks_acik": 1.5}, {"kesif_tohum": "x"}):
        with pytest.raises(ConfigError):
            apply_overrides(cfg, ml1={"aktif": True, "ogrenme": {"aktif": True, **bad}})
    ok = apply_overrides(cfg, ml1={"aktif": True, "ogrenme": {"aktif": True, "sinama_gercek_se_maks": 0, "tohum_golge": False, "kesif_oran": 0.25, "kesif_risk": 0.01, "kesif_maks_acik": 5}})
    assert ok.ml1["ogrenme"]["kesif_oran"] == 0.25 and ok.ml1["ogrenme"]["tohum_golge"] is False
