"""P1-0: olcum kayit defteri (`trader_engine.olcumler`) ile `docs/arayuz/inceleme-200.md` birebir; ozet.json; hata yalitimi; tek-seferlik satir."""
from __future__ import annotations

import dataclasses
import json
import re
import sys
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "ml1"))
pytest.importorskip("pyarrow")

from olcum_destek import D0, Gorunum, islem, sahte_ogren, seri_1dk  # noqa: E402
from trader_engine import ml1_sanal as SN  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402

DOC = ROOT / "docs" / "arayuz" / "inceleme-200.md"
KIMLIK = re.compile(r"`([a-z0-9_]+)`")
ZAMAN = {"veri": "veri yetince", "canli": "canlı"}
CEVRIMDISI = "cevrimdisi"          # kayit defterinde OLMAYAN, onceden yazilmis kurali olan cevrimdisi arastirma satirlari (zaman: "çevrimdışı")
UST = ("baslik", "aciklama", "karar_noktasi", "karar_kurali", "yarar_kurali")


def _satirlar():
    out = []
    for ln in DOC.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("|") or set(ln.replace("|", "").strip()) <= {"-", " "}:
            continue
        h = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
        if h[0] == "soru":
            assert h == ["soru", "ölçüm", "grup", "ne zaman", "karar kuralı (önceden yazıldı)"]
            continue
        out.append(h)
    return out


def test_belge_tablosu_belgede_aynen_ve_19_kimlik():
    assert OL.belge_tablosu() in DOC.read_text(encoding="utf-8")
    assert len(OL.KAYIT) == 19 and "cevrimdisi" not in OL.KAYIT
    for ad, o in OL.KAYIT.items():
        assert all(getattr(o, k).strip() for k in UST), ad
        assert len(o.baslik) <= 40 and o.bakis in ("veri", "canli"), ad
        assert o.aciklama.endswith(".") and len(re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ])", o.aciklama)) == 1, (ad, o.aciklama)    # tek sade cumle
        assert o.yarar_kurali.startswith("Evet = ") and "aksi halde henüz bilinmiyor" in o.yarar_kurali, ad
    assert OL.BIRLESIK_KURAL in DOC.read_text(encoding="utf-8")


def test_her_olcumun_grubu_var_ve_bes_grup():
    assert all(o.grup in OL.GRUPLAR for o in OL.KAYIT.values())
    assert set(o.grup for o in OL.KAYIT.values()) | {c["grup"] for c in OL.CEVRIMDISI} == set(OL.GRUPLAR) and len(OL.GRUPLAR) == 5
    with pytest.raises(ValueError):
        OL.olcum("x_yok", soru="s", bakis="veri", tur="ozet", baslik="b", aciklama="a.", karar_noktasi="k", karar_kurali="k", yarar_kurali="y")


def test_kimlik_basina_tam_bir_satir_ve_kural_birebir():
    sat = _satirlar()
    gorulen, cevrimdisi = [], []
    for soru, olc, grup, zaman, kural in sat:
        ids = KIMLIK.findall(olc)
        assert len(ids) == 1, f"satir basina tek kimlik: {olc!r}"
        if zaman == "çevrimdışı":
            assert ids == [CEVRIMDISI]
            cevrimdisi.append((soru, kural))
            continue
        ad = ids[0]
        gorulen.append(ad)
        assert grup == OL.KAYIT[ad].grup, ad
        assert zaman == ZAMAN[OL.KAYIT[ad].bakis] and zaman in ("veri yetince", "canlı"), ad
        assert kural == OL.KAYIT[ad].karar_kurali and soru == OL.KAYIT[ad].soru, ad
    assert sorted(gorulen) == sorted(OL.KAYIT) and len(gorulen) == 19
    assert cevrimdisi == [(c["soru"], c["karar_kurali"]) for c in OL.CEVRIMDISI] and "≥ 100 işlem tabanı" in cevrimdisi[0][1] and "15m kalıcı kapanır" in cevrimdisi[0][1]
    assert any("15m + HTF" in q for q, _ in cevrimdisi)


def test_belgede_eski_kural_ve_eski_baslik_yok():
    t = DOC.read_text(encoding="utf-8")
    assert "0,15 R" not in t and "n ≥ 40" not in t
    assert t.startswith("# Veri yetince bakılacak sorular (eski adı: 200/300 listesi)")
    assert "| 200 |" not in t and "| 300 |" not in t


def test_ust_verisiz_olcum_valueerror():
    for eksik in UST:
        kw = {k: "x." for k in UST}
        kw[eksik] = ""
        with pytest.raises(ValueError):
            OL.olcum("deneme_olcumu", soru="s", bakis="veri", tur="ozet", **kw)(lambda y, D: {})
    with pytest.raises(ValueError):
        OL.olcum("deneme_olcumu", soru="s", bakis="veri", tur="ozet")(lambda y, D: {})
    with pytest.raises(ValueError):
        OL.olcum("deneme_olcumu", soru="s", bakis="200", tur="ozet", **{k: "x." for k in UST})(lambda y, D: {})
    assert "deneme_olcumu" not in OL.KAYIT


def _yon(tmp, ogren=None, view=None):
    y = OL.OlcumYonetici(tmp / "olcum", now_fn=lambda: D0, ml1_cfg={"ogrenme": {}}, view=view, ogren=ogren or sahte_ogren(),
                         maliyet_fn=lambda p, t: SN.Maliyet(), trail_atr_fn=lambda: 2.0)
    assert y.baslat(D0)
    return y


def test_ozet_her_olcumu_icerir(tmp_path):
    y = _yon(tmp_path)
    y.adim(D0)
    oz = json.loads((tmp_path / "olcum" / "ozet.json").read_text())
    assert oz["sema"] == 1 and set(oz["olcumler"]) == set(OL.KAYIT)
    assert {b["durum"] for b in oz["olcumler"].values()} <= {"veri_yok", "ok"}
    assert all(b["soru"] and b["bakis"] for b in oz["olcumler"].values())
    for ad, b in oz["olcumler"].items():                                         # ust veri + karar + yarar + ilerleme her blokta
        assert all(b[k] == getattr(OL.KAYIT[ad], k) for k in UST), ad
        assert b["karar"] in ("oner", "kapat", "bekle") and b["yarar"] in ("evet", "hayir", "bilinmiyor") and "ilerleme" in b, ad
    assert oz["cevrimdisi"] == [dict(c) for c in OL.CEVRIMDISI] and oz["sira"] == list(OL.KAYIT)


def test_olcum_hatasi_motoru_dusurmez(tmp_path, monkeypatch):
    def boom(yon, D):
        raise RuntimeError("patladi")
    monkeypatch.setitem(OL.KAYIT, "eksik_dakika_stop", dataclasses.replace(OL.KAYIT["eksik_dakika_stop"], fn=boom))
    y = _yon(tmp_path)
    y.adim(D0)
    oz = json.loads((tmp_path / "olcum" / "ozet.json").read_text())["olcumler"]
    assert oz["eksik_dakika_stop"]["durum"] == "hata" and oz["eksik_dakika_stop"]["hata"] == "RuntimeError"
    assert all(oz["eksik_dakika_stop"][k] == getattr(OL.KAYIT["eksik_dakika_stop"], k) for k in UST)      # hata blogunda da ust veri
    assert oz["eksik_dakika_stop"]["karar"] == "bekle" and oz["eksik_dakika_stop"]["yarar"] == "bilinmiyor" and oz["eksik_dakika_stop"]["ilerleme"] is None
    assert oz["golge_gercek"]["durum"] in ("veri_yok", "ok")


def test_ayni_ad_iki_kez_kaydedilemez():
    with pytest.raises(ValueError):
        OL.olcum("eksik_dakika_stop", soru="x", bakis="veri", tur="ozet", **{k: "x." for k in UST})(lambda y, D: {})


def test_islem_olcumu_bir_kez_yazar(tmp_path):
    view = Gorunum({"BTC/USDT": seri_1dk([100.0] * 30 + [103.0] * 330)})
    isl = islem()
    og = sahte_ogren(isl)
    D = D0 + timedelta(hours=6)
    y = _yon(tmp_path, og, view)

    def satirlar():
        return [json.loads(x) for f in (tmp_path / "olcum").glob("satirlar-*.jsonl") for x in f.read_text().splitlines()
                if json.loads(x)["olcum"] == "golge_gercek"]
    y.adim(D)
    assert len(satirlar()) == 1
    y.adim(D + timedelta(hours=3))
    assert len(satirlar()) == 1
    y2 = _yon(tmp_path, og, view)                                      # yeniden baslatma
    y2.adim(D + timedelta(hours=6))
    assert len(satirlar()) == 1


def test_dagitik_sayac_yok():
    from trader_engine.brokers.paper import PaperBroker
    from trader_engine.engine import _STATUS_COUNTERS
    assert PaperBroker._COUNTER_KEYS if hasattr(PaperBroker, "_COUNTER_KEYS") else True
    from trader_engine.brokers import paper
    assert paper._COUNTER_KEYS == ("mark_fallbacks", "minute_gaps", "funding_missing", "rejects", "duplicates", "anomalies")
    assert _STATUS_COUNTERS == ("callback_errors", "data_gaps", "ledger_errors", "outbox_failed", "unknown_orders", "mark_fallbacks",
                                "minute_gaps", "funding_missing", "exit_data_gap")


def test_cozulemeyen_islem_35_gunde_vazgecilir(tmp_path):
    isl = islem(exit_ts=D0)
    y = _yon(tmp_path, sahte_ogren(isl), Gorunum({"BTC/USDT": seri_1dk([100.0] * 10, start=D0 + timedelta(hours=1))}))   # karar mumu yok

    def golge():
        return [r for r in (json.loads(x) for f in (tmp_path / "olcum").glob("satirlar-*.jsonl") for x in f.read_text().splitlines())
                if r["olcum"] == "golge_gercek"]
    y.adim(D0 + timedelta(days=1))
    assert golge() == []
    y.adim(D0 + timedelta(days=36))
    assert [r.get("durum") for r in golge()] == ["cozulemedi"]
