"""KOLLAR sekmesi (`kollar_gorunum`): aile eslemesi, agirlikli toplam, kasa sifirlama filtresi, eksik kaynak, sekme cizimi."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from panel_support import NOW, ROOT, Env, status_doc, z
from trader_core import kollar_gorunum as KG
from trader_core import panel_pano as PP
from trader_core import tg_sade as TS
from trader_panel import snapshot as SN
from trader_panel.data import PanelData, load_config

STATIC = ROOT / "src" / "trader_panel" / "static"
UTC = timezone.utc


# aile: (kol sayisi, islem, agirlikli ort. net R, kazanma %, artida kol)  -- adim8_brut.csv'den
BEKLENEN = {
    "İndikatör": (34, 1318179, -0.13, 30, 3),
    "Grafik formasyon": (27, 407616, -0.17, 40, 1),
    "Price action": (14, 99655, -0.18, 36, 2),
    "Mum formasyonu": (12, 342702, -0.21, 34, 1),
    "İlk kollar": (24, 174138, -0.21, 35, 0),
}


def test_aile_eslemesi():
    assert KG.aile("PA2-BOLGE@4h") == "Price action"
    assert KG.aile("GF1-OBO@1h") == "Grafik formasyon"
    assert KG.aile("MF1-YUTAN@1d") == "Mum formasyonu"
    assert KG.aile("IN1-STOK@1h") == "İndikatör"
    for a in ("T1@4h", "TF1@1h", "F1@1h", "B1@1d", "H2@1h", "S1@1d", "R1@1h", "T1-SEVIYE@4h", "T1-GERI3@1h", "", None):
        assert KG.aile(a) == "İlk kollar", a
    assert KG.aile("PA2") == "Price action" and KG.aile("pa2@1h") == "Price action"


def test_gecmis_agirlikli_toplam_csv_ile_ayni():
    g = KG.gecmis_bolumu(None)
    assert g["not"] == "04.2021–11.2026 geçmiş veride 'açsaydık' hesabı, masraflar düşülmüş"
    f = {a["ad"]: a for a in g["aileler"]}
    assert set(f) == set(BEKLENEN) and [a["ad"] for a in g["aileler"]] == list(KG.AILE_SIRA)
    for ad, (kol, n, r, kaz, art) in BEKLENEN.items():
        a = f[ad]
        assert (a["arm_sayisi"], a["n"], round(a["ort_r"], 2), a["kazanma"], a["pozitif"]) == (kol, n, r, kaz, art), ad
        assert len(a["kollar"]) == kol and [k["n"] for k in a["kollar"]] == sorted((k["n"] for k in a["kollar"]), reverse=True)
        assert a["yuz_dolar"] is None                                   # 1R yoksa sutun yok
    assert f["İndikatör"]["n_txt"] == "1.318.179" and f["İndikatör"]["ort_r_txt"] == "−0,13" and f["İndikatör"]["kazanma_txt"] == "%30"
    assert sum(a["arm_sayisi"] for a in g["aileler"]) == 111


def test_gecmis_kol_adi_turkce_ve_az_veri(tmp_path):
    y = tmp_path / "g.json"
    y.write_text(json.dumps({"kollar": [{"arm_id": "T1@4h", "n": 10, "sum_w": 2.0, "net_r": 0.5, "win_net": 0.6},
                                        {"arm_id": "T1@1h", "n": 100, "sum_w": 20.0, "net_r": -0.1, "win_net": 0.3}]}))
    a = KG.gecmis_bolumu(20.0, y)["aileler"][0]
    assert [k["n"] for k in a["kollar"]] == [100, 10] and a["kollar"][0]["ad"] == TS.kol_adi("T1@1h") and " · 1 saat" in a["kollar"][0]["ad"]
    assert a["kollar"][1]["az_veri"] is True and a["kollar"][0]["az_veri"] is False and a["az_veri"] is False
    assert a["ort_r"] == pytest.approx((0.5 * 2 + -0.1 * 20) / 22) and a["pozitif"] == 1
    assert a["yuz_dolar"] == TS.isaretli(a["ort_r"] * 100 * 20.0, 0) + " $"


def test_bir_r_ve_aciklama():
    assert KG.bir_r_dolar({"day_start_equity": 2000.0, "risk_ladder": {"effective_risk": 0.01}}) == pytest.approx(20.0)
    for s in (None, {}, {"day_start_equity": 2000.0}, {"day_start_equity": 2000.0, "risk_ladder": {"effective_risk": None}}, {"risk_ladder": {"effective_risk": 0.01}}):
        assert KG.bir_r_dolar(s) is None
    assert "(şu an ≈ 20 $)" in KG.aciklama(20.0) and "≈" not in KG.aciklama(None)
    assert KG.aciklama(20.0) == ("1R = bir işlemde riske edilen para (şu an ≈ 20 $). +0,10 R üstü iyi, 0 civarı başa baş, −0,10 R altı kasayı eritir. "
                                 "30 işlemden az olan kollarda sonuç tesadüf olabilir.")


def _sanal(yol: Path, satirlar):
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        f.write("bozuk satir\n")
        for i, (arm, r, gun) in enumerate(satirlar):
            sid = f"s{i}"
            f.write(json.dumps({"t": "aday", "sid": sid, "entry_ref": 1.0, "stop": 0.9}) + "\n")
            f.write(json.dumps({"t": "sonuc", "sid": sid, "arm_id": arm, "pair": "ETH/USDT", "tf": "1h", "side": "long", "r_net": r,
                                "decision_ts": z(NOW - timedelta(days=gun, hours=1)), "exit_ts": z(NOW - timedelta(days=gun))}) + "\n")


def test_sanal_son_30_gun_ve_aile(tmp_path):
    y = tmp_path / "sanallar-2026-11.jsonl"
    _sanal(y, [("PA2-FVG@1h", 1.0, 1), ("PA2-FVG@1h", -1.0, 2), ("PA2-FVG@1h", -1.0, 3), ("PA2-BOLGE@4h", 0.5, 4), ("T1@4h", -0.2, 5), ("T1@4h", 3.0, 45)])
    b = KG.sanal_bolumu([y], NOW, 20.0)
    f = {a["ad"]: a for a in b["aileler"]}
    assert set(f) == {"Price action", "İlk kollar"}
    pa = f["Price action"]
    assert pa["n"] == 4 and pa["ort_r"] == pytest.approx((1 - 1 - 1 + 0.5) / 4) and pa["kazanma"] == 50 and pa["az_veri"] is True and "pozitif" not in pa
    assert [k["n"] for k in pa["kollar"]] == [3, 1]
    assert f["İlk kollar"]["n"] == 1                                    # 45 gunluk islem disarida
    assert KG.sanal_bolumu([], NOW, None) is None and KG.sanal_bolumu([tmp_path / "yok.jsonl"], NOW, None) == {"aileler": []}


def _env_ledger(tmp_path, reset: str | None):
    e = Env(tmp_path)
    if reset:
        (e.root / "var/learner/pano_baslangic.json").write_text(json.dumps({"ts": reset, "id": "k1", "bakiye": 2000.0}))
    return e


def test_gercek_kasa_sifirlama_filtresi(tmp_path):
    e = _env_ledger(tmp_path, None)
    lp = str(e.root / "var/learner/ledger.sqlite")
    tum = KG.gercek_bolumu(PP.Ctx(lp, "learner"), None)
    assert tum["aileler"][0]["ad"] == "İlk kollar" and tum["aileler"][0]["n"] == 5            # 14-16 Kasim: 5 kapanan
    e.close()
    e2 = _env_ledger(tmp_path / "b", "2026-11-16T00:00:00Z")
    ctx = PP.Ctx(str(e2.root / "var/learner/ledger.sqlite"), "learner")
    g = KG.gercek_bolumu(ctx, 10.0)["aileler"][0]
    assert g["n"] == 2 == len([t for t in ctx.closed]) and g["kazanma"] == 50 and g["ort_r"] is not None   # yalniz sifirlamadan sonra kapananlar
    assert g["kollar"][0]["ad"] == TS.kol_adi("R1", "1h") and g["yuz_dolar"] is not None
    e2.close()


def test_eksik_kaynak_yalniz_kendi_bolumunu_bozar(tmp_path):
    v = KG.kollar_view(None, None, [], NOW, tmp_path / "yok.json")
    assert v["gecmis"] is None and v["sanal"] is None and v["gercek"] is None and v["yuz_dolar_var"] is False and v["r1"] is None
    (tmp_path / "bozuk.json").write_text("{")
    assert KG.gecmis_bolumu(None, tmp_path / "bozuk.json") is None
    e = Env(tmp_path / "e")
    ctx = PP.Ctx(str(e.root / "var/learner/ledger.sqlite"), "learner")
    v2 = KG.kollar_view(ctx, status_doc(NOW) | {"risk_ladder": {"effective_risk": 0.01}}, [], NOW)
    assert v2["gecmis"] is not None and v2["gercek"] is not None and v2["sanal"] is None and v2["r1"] == pytest.approx(10.0)
    e.close()


def _pano(e):
    return PanelData(load_config(e.cfg_path), clock=lambda: NOW).pano("learner")


def test_pano_govdesinde_kollar_ve_eksik_kaynakta_pano_calisir(tmp_path):
    e = Env(tmp_path)
    p = _pano(e)
    assert p["ok"] is True and p["kollar"]["gecmis"] is not None and p["kollar"]["gercek"] is not None
    assert p["kollar"]["sanal"] is None and p["kollar"]["yuz_dolar_var"] is False                    # sanal dosya ve risk_ladder yok
    e.write_status("learner", 5, risk_ladder={"effective_risk": 0.01})
    _sanal(e.root / "var/learner/ml1_ogren/sanallar-2026-11.jsonl", [("IN1-STOK@1h", 0.3, 1)])
    p = _pano(e)
    assert p["kollar"]["sanal"]["aileler"][0]["ad"] == "İndikatör" and p["kollar"]["r1"] == pytest.approx(10.0)      # status_doc gun basi 1.000 $ x %1
    assert "(şu an ≈ 10 $)" in p["kollar"]["aciklama"] and p["kollar"]["gecmis"]["aileler"][0]["yuz_dolar"].endswith(" $")
    e.close()


def test_sekme_cizilir_statik_ve_gomulu():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert "['kapanan', 'KAPANAN'], ['kollar', 'KOLLAR'], ['kz', 'K/Z']" in js and "tabKollar(" in js and "veri yok" in js
    h = (STATIC / "index.html").read_text(encoding="utf-8")
    assert h.index("sek-kapanan") < h.index('id="sek-kollar"') < h.index("sek-kz")
    assert "Geçmiş (2021’den bugüne, sanal)" in js and "Açılmayan işlemler (sanal, son 30 gün)" in js and "Gerçek işlemler (kasa sıfırlamadan beri)" in js


def test_snapshot_html_kollar_verisi_gomulu(tmp_path):
    e = Env(tmp_path)
    html = SN.render(PanelData(load_config(e.cfg_path), clock=lambda: NOW))
    e.close()
    m = re.search(r'window\.__SNAPSHOT__=(\{.*?\});</script>', html, re.S)
    snap = json.loads(m.group(1))
    k = snap["data"]["/api/pano?bot=learner"]["kollar"]
    assert k["gecmis"]["aileler"][0]["ad"] == "Price action" and "KOLLAR" in html and "tabKollar" in html
