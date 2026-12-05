"""P2b-2: ust dilim yonu + kume baglami: YALNIZ kayit (model girdisi ve karar degismez)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402
import test_ml1_ogren as TO  # noqa: E402
from olcum_destek import D0, sahte_ogren  # noqa: E402

from trader_engine import ml1_gate as MG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402


@pytest.fixture(scope="module")
def hist(tmp_path_factory):
    d = tmp_path_factory.mktemp("baglam_hist") / "hist"
    T.write_history(d)
    return d


def _h4(n, egim=1.0, son=pd.Timestamp("2026-11-20 00:00", tz="UTC")):
    idx = pd.date_range(end=son - pd.Timedelta(hours=4), periods=n, freq="4h", tz="UTC")
    c = 100.0 + egim * np.arange(n, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1.0}, index=idx)


def _gate_ile(tf, h4, trig=None, D=pd.Timestamp("2026-11-20 00:00", tz="UTC")):
    g = MG.Ml1Gate({"aktif": True})
    g._bars[("BTC/USDT", tf)] = (trig if trig is not None else h4, h4)
    return g, D


def test_yukselen_seri_ust_yonler_pozitif_kisa_gecmis_none():
    g, D = _gate_ile("1h", _h4(300))
    b = g._baglam("BTC/USDT", "1h", "long", D)
    assert b["ust_4s_yon"] == 1 and b["ust_1g_yon"] == 1 and b["yon_uyum_1g"] is True and b["ust_uyum"] is True and b["ust_1w_yon"] is None
    assert g._baglam("BTC/USDT", "1h", "short", D)["yon_uyum_1g"] is False
    g2, D = _gate_ile("1h", _h4(30))
    b2 = g2._baglam("BTC/USDT", "1h", "long", D)
    assert b2["ust_4s_yon"] is None and b2["ust_1g_yon"] is None and b2["yon_uyum_1g"] is None and b2["ust_uyum"] is None
    g3, D = _gate_ile("1h", _h4(300, egim=-1.0))
    assert g3._baglam("BTC/USDT", "1h", "short", D)["ust_uyum"] is True


def test_dilime_gore_ust_dilimler_4s_1g_1w():
    g, D = _gate_ile("4h", _h4(300))
    b = g._baglam("BTC/USDT", "4h", "long", D)
    assert b["ust_4s_yon"] is None and b["ust_1g_yon"] == 1 and b["ust_1w_yon"] is None and b["ust_uyum"] is True
    gunluk = _h4(120 * 6).resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    gunluk.index = gunluk.index                                         # 1g mumlari (UTC gun acilisi)
    g1d, D1 = _gate_ile("1d", _h4(120 * 6), trig=gunluk, D=gunluk.index[-1] + pd.Timedelta(days=1))
    b1 = g1d._baglam("BTC/USDT", "1d", "long", D1)
    assert b1["ust_1w_yon"] == 1 and b1["ust_4s_yon"] is None and b1["ust_1g_yon"] is None and b1["ust_uyum"] is True
    gk, Dk = _gate_ile("1d", _h4(6 * 20), trig=gunluk.iloc[:20], D=gunluk.index[19] + pd.Timedelta(days=1))
    assert gk._baglam("BTC/USDT", "1d", "long", Dk)["ust_1w_yon"] is None          # < 10 tam hafta


def test_yalniz_kapanmis_mumlar_D_deki_acik_mum_sonucu_degistirmez():
    h4 = _h4(300)
    D = h4.index[-1] + pd.Timedelta(hours=4)
    g, _ = _gate_ile("1h", h4, D=D)
    a = g._baglam("BTC/USDT", "1h", "long", D)
    acik = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}, index=[D])      # D'de ACILAN mum: cok dusuk kapanis
    g2, _ = _gate_ile("1h", pd.concat([h4, acik]), D=D)
    assert g2._baglam("BTC/USDT", "1h", "long", D) == a


def test_kume_fn_ve_hata_yalitimi():
    g, D = _gate_ile("1h", _h4(300))
    g.kume_fn = lambda p: "kripto_buyuk"
    assert g._baglam("BTC/USDT", "1h", "long", D)["kume"] == "kripto_buyuk"
    g.kume_fn = lambda p: (_ for _ in ()).throw(RuntimeError("x"))
    assert g._baglam("BTC/USDT", "1h", "long", D) is None and g.counters["ml1_ogren_log_hata"] == 1


def _kayit(hist, tmp_path, monkeypatch=None, bozuk=False):
    g = MG.Ml1Gate({"aktif": True, "paket_yolu": str(tmp_path / "yok.json")})
    g.kume_fn = lambda p: "kripto_buyuk"
    kayitlar = []
    g.ogren = SimpleNamespace(islem_alindi=lambda r: kayitlar.append(r))
    if bozuk:
        monkeypatch.setattr(MG.Ml1Gate, "_ust_yonler", lambda self, *a: (_ for _ in ()).throw(RuntimeError("bozuk")))
    Dd, r, w, h4w, c = TO._frame("1h", "BTC/USDT", 3000, hist, "T1")
    g.observe("BTC/USDT", Dd, "1h", r, w, h4w)
    g.prepare("BTC/USDT", Dd, (c,))
    g.note_taken("BTC/USDT", "T1@1h", "long", Dd, 1, 1)
    return kayitlar


def test_alinan_kayitta_baglam_var_x_ayni_bozuksa_aday_yine_kaydedilir(hist, tmp_path, monkeypatch):
    (k,) = _kayit(hist, tmp_path)
    assert set(k["baglam"]) == {"kume", "ust_4s_yon", "ust_1g_yon", "ust_1w_yon", "yon_uyum_1g", "ust_uyum"} and k["baglam"]["kume"] == "kripto_buyuk"
    from trader_ml.ml1 import model as M
    assert len(k["x"]) == len(M.feature_names()) and "baglam" not in M.feature_names()
    monkeypatch.setattr(MG.Ml1Gate, "_baglam", lambda self, *a: None)
    (k0,) = _kayit(hist, tmp_path / "b")
    assert k0["x"] == k["x"] and k0["baglam"] is None                                  # x bit bit ayni
    monkeypatch.undo()
    (kb,) = _kayit(hist, tmp_path / "c", monkeypatch, bozuk=True)
    assert kb["baglam"] is None and kb["x"] == k["x"]


def test_ogrenicide_baglam_etiketli_satirlara_yayilir(tmp_path):
    og = TO._ogrenici(tmp_path, TO.SahteDefter(), min_islem=1)
    TO._al(og, 1, y=1)
    og.bekleyen[1001]["baglam"] = {"kume": "hisse", "ust_uyum": True}
    og.ledger.kapat(1001, 1001, "BTC/USDT", "long", 0.8, TO.NOW - pd.Timedelta(hours=1))
    assert og.topla(TO.NOW) == 1
    d = og.etiketli()
    assert d["baglam"].iloc[0] == {"kume": "hisse", "ust_uyum": True} and d["r_net"].iloc[0] == 0.8 and d["arm_id"].iloc[0] == "T1@1h"
    og2 = TO._ogrenici(tmp_path, og.ledger, min_islem=1)                                # yeniden baslatma: sonuclar dosyasindan geri gelir
    assert og2.etiketli()["baglam"].iloc[0] == {"kume": "hisse", "ust_uyum": True}


def test_ozet_kirilim_elle_ornek_ve_kapsama():
    def satir(i, uyum, kume, y, r, sanal=False, gun=1):
        return {"decision_ts": D0 - pd.Timedelta(days=gun), "y": y, "r_net": r, "sanal": sanal, "arm_id": "T1@1h", "exit_ts": pd.NaT,
                "baglam": None if uyum is None else {"kume": kume, "ust_uyum": uyum, "yon_uyum_1g": uyum}}
    rows = [satir(1, True, "kripto", 1, 1.0), satir(2, True, "kripto", 0, -1.0), satir(3, True, "hisse", 1, 2.0), satir(4, False, "kripto", 0, -1.0),
            satir(5, False, "hisse", 0, -0.5), satir(6, True, "kripto", 1, 1.0, sanal=True), satir(7, None, None, 1, 1.0, gun=40)]
    d = pd.DataFrame(rows)
    o = OL.baglam_ozeti(d)
    g = o["gercek"]
    assert g["n"] == 5 and g["ust_uyum"]["True"] == {"n": 3, "kazanma": 0.666667, "ort_r": 0.666667} and g["ust_uyum"]["False"] == {"n": 2, "kazanma": 0.0, "ort_r": -0.75}
    assert g["ust_uyum_fark"] == {"n_uyumlu": 3, "n_uyumsuz": 2, "fark_ort_r": 1.416667} and g["kume"]["hisse"]["n"] == 2 and o["sanal"]["n"] == 1
    yon = SimpleNamespace(ogren=sahte_ogren(etiketli=d), saatlik=lambda a, D: True)
    out = OL.KAYIT["baglam_kaydi"].fn(yon, D0)
    assert out["kapsama"] == {"n": 6, "dolu": 6, "oran": 1.0}                              # son 30 gun: gun=40 satiri disarida
