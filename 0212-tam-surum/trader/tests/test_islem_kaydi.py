"""islem_kaydi: saf yazici (ag/dosya yok; CLI yalniz tmp_path)."""
import json
from types import SimpleNamespace as NS

from trader_core import islem_kaydi as K


def _trade(**kw):
    d = dict(trade_id=7, pair="BTC/USDT", side="long", setup="T1", arm_id="arm1", entry_price=100.0, exit_price=103.0, planned_stop=98.0,
             fee_entry=0.1, fee_exit=0.2, funding_paid=0.05, r_multiple=1.4, exit_reason="target", exit_ts="2026-01-02T00:00:00+00:00")
    d.update(kw)
    return NS(**d)


def test_gercek_alanlar():
    r = K.satir_gercek(_trade(), NS(bar_close_ts="2026-01-01T00:00:00+00:00", trigger_tf="1h"))
    assert r["id"] == "g7" and r["kaynak"] == "gercek" and r["tf"] == "1h" and r["arm_id"] == "arm1"
    assert r["ucret"] == 0.30000000000000004 and r["ilk_stop"] == 98.0 and r["r"] == 1.4 and r["neden"] == "target"
    assert set(r) == set(K.ALANLAR)


def test_gercek_eksik_alan_firlatmaz():
    r = K.satir_gercek(NS(trade_id=1), None)
    assert r["id"] == "g1" and r["r"] is None and r["ucret"] is None and r["tf"] is None
    assert K.satir_gercek(object())["kaynak"] == "gercek"


def test_gercek_nan_none():
    assert K.satir_gercek(_trade(r_multiple=float("nan")))["r"] is None


def test_sanal_aday_ile():
    s = {"t": "sonuc", "sid": "s|k", "decision_ts": "d", "exit_ts": "e", "pair": "ETH/USDT", "tf": "4h", "side": "short", "arm_id": "a", "r_net": -1.0,
         "exit_reason": "stop"}
    r = K.satir_sanal(s, {"entry_ref": 10.0, "stop": 11.0})
    assert (r["kaynak"], r["giris"], r["ilk_stop"], r["cikis"], r["ucret"], r["r"]) == ("sanal", 10.0, 11.0, None, None, -1.0)
    assert K.satir_sanal({}, None)["id"] is None


def test_birlestir_tekil_sirala_kirp():
    rows = [{"id": str(i), "cikis_ts": f"2026-01-01T00:00:{i:02d}"} for i in range(10)]
    rows.append({"id": "3", "cikis_ts": "2026-01-01T00:00:03", "r": 9})
    out = K.birlestir(rows[::-1], maks=4)
    assert [d["id"] for d in out] == ["6", "7", "8", "9"]
    assert K.birlestir(rows, maks=0) == []
    assert next(d for d in K.birlestir(rows) if d["id"] == "3")["r"] == 9
    assert len(K.birlestir({"id": str(i)} for i in range(6000))) == K.MAKS_SATIR


def test_jsonl_gecerli():
    txt = K.jsonl([K.satir_gercek(_trade())])
    assert txt.endswith("\n") and json.loads(txt)["id"] == "g7"
    assert K.jsonl([]) == ""


def test_sanal_satirlari_dosya(tmp_path):
    p = tmp_path / "sanallar-2026-01.jsonl"
    p.write_text("\n".join([json.dumps({"t": "aday", "sid": "s1", "entry_ref": 5.0, "stop": 4.0}), "bozuk{",
                            json.dumps({"t": "sonuc", "sid": "s1", "pair": "X", "r_net": 0.5}),
                            json.dumps({"t": "iptal", "sid": "s2"})]) + "\n")
    out = K.sanal_satirlari([p, tmp_path / "yok.jsonl"])
    assert len(out) == 1 and out[0]["giris"] == 5.0 and out[0]["r"] == 0.5


def test_cli_kaynaksiz_bos_dosya(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    out = tmp_path / "o" / "islemler_v1.jsonl"
    assert K.main(["--config-dir", str(cfg), "--out", str(out)], environ={"TRADER_DATA_ROOT": str(tmp_path)}) == 0
    assert out.read_text() == ""
