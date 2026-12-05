"""01.12 sahip karari: aday listesi (config/aday_listesi.json) Binance USDT-M'de TRADING mi; sonuc feed_meta + ml/durum.json `aday_binance`.
Bilgi amaclidir; islem mantigina girmez, hicbir kosulda firlatmaz."""
from __future__ import annotations

import json
from pathlib import Path

from trader_engine import engine as EN
from trader_engine.marketdata import feed as F
from trader_engine.marketdata.store import MarketStore

ROOT = Path(__file__).resolve().parents[2]
INFO = {"symbols": [{"symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL"},
                    {"symbol": "NVDAUSDT", "status": "TRADING", "contractType": "TRADIFI_PERPETUAL"},
                    {"symbol": "ZECUSDT", "status": "SETTLING", "contractType": "PERPETUAL"},
                    {"symbol": "XYZUSDT", "status": "TRADING", "contractType": "CURRENT_QUARTER"}]}


def test_aday_listesi_dosyasi_sekli():
    d = json.loads((ROOT / "config" / "aday_listesi.json").read_text(encoding="utf-8"))
    assert d["emtia"] == ["XAU", "XAG", "XPT", "XPD", "BZ", "COPPER", "NATGAS"]
    for k in ("kripto", "hisse", "emtia"):
        assert d[k] and len(d[k]) == len(set(d[k]))
    assert d["kripto"][:3] == ["BTC", "ETH", "BNB"] and d["hisse"][:2] == ["AAPL", "NVDA"]


def test_aday_yaz_var_yok_ve_meta(tmp_path):
    st = MarketStore(tmp_path / "m.sqlite")
    F.aday_yaz(st, INFO, ["BTC/USDT", "NVDA/USDT", "ZEC/USDT", "XYZ/USDT", "YOKTUR/USDT"], ("PERPETUAL", "TRADIFI_PERPETUAL"), 123)
    o = json.loads(st.meta_get("aday_binance"))
    assert o["var"] == ["BTC/USDT", "NVDA/USDT"] and o["yok"] == ["ZEC/USDT", "XYZ/USDT", "YOKTUR/USDT"] and o["ts_ms"] == 123
    st.close()


def test_aday_yaz_bozuk_bilgide_firlatmaz(tmp_path):
    st = MarketStore(tmp_path / "m.sqlite")
    F.aday_yaz(st, {"symbols": None}, ["BTC/USDT"], ("PERPETUAL",), 1)      # firlatmaz
    assert st.meta_get("aday_binance") is None
    st.close()


def test_feed_config_aday_listesinden_gelir():
    cfg = F.feed_config_from_base(str(ROOT / "config"), "paper")
    assert "BTC/USDT" in cfg.aday_pairs and "NATGAS/USDT" in cfg.aday_pairs and len(cfg.aday_pairs) == len(set(cfg.aday_pairs))


def test_motor_okuyucusu_durum_alani(tmp_path):
    st = MarketStore(tmp_path / "m.sqlite")
    F.aday_yaz(st, INFO, ["BTC/USDT", "ZEC/USDT"], ("PERPETUAL",), 7)
    view = type("V", (), {"_store": st})()
    assert EN._aday_binance(view) == {"aday_binance": {"var": ["BTC/USDT"], "yok": ["ZEC/USDT"], "ts_ms": 7}}
    assert EN._aday_binance(object()) == {}                                  # kaynak yoksa bos, firlatmaz
    st.close()


def test_durum_json_aday_alani_eklenir_ve_firlatmaz(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "ml1"))
    from datetime import datetime, timezone
    import test_ml1_ogren as TO
    from trader_engine import ml1_ogren as OG
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    og = OG.Ml1Ogrenici(tmp_path / "og", tmp_path / "ml1_package.json", now_fn=lambda: now, ledger=TO.SahteDefter(), min_islem=240)
    og.ek_durum_fn = lambda: {"aday_binance": {"var": ["BTC/USDT"], "yok": ["ZEC/USDT"], "ts_ms": 1}, "asama": "EZMEZ"}
    og._durum_yaz(now)
    d = json.loads((tmp_path / "og" / "durum.json").read_text())
    assert d["aday_binance"] == {"var": ["BTC/USDT"], "yok": ["ZEC/USDT"], "ts_ms": 1} and d["asama"] != "EZMEZ"   # mevcut alan ezilmez
    og.ek_durum_fn = lambda: 1 / 0
    og._durum_yaz(now)                                                       # firlatmaz
    assert "aday_binance" not in json.loads((tmp_path / "og" / "durum.json").read_text())
