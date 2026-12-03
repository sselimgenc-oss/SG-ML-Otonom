"""01.12 sahip karari: aday listesi (config/aday_listesi.json) Binance USDT-M'de TRADING mi; sonuc feed_meta + ml/durum.json `aday_binance`.
Bilgi amaclidir; islem mantigina girmez, hicbir kosulda firlatmaz."""
from __future__ import annotations

import json
from pathlib import Path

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




