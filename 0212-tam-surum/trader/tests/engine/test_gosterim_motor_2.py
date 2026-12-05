"""Motor/yayin 2. tur (sahip onayli): equity zirvesi (yalniz gosterim), gun basi anahtari TSI, tek gunluk limit tabani, kasa sifirlama zirve sifirlari,
yavas karar adimi kaydi, minute_gaps notu. Alim-satim kararlarini DEGISTIRMEZ (kararlar zaten `day_start` degerini okur; yalniz anahtarin takvimi TSI oldu)."""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from trader_core import panel_data as P  # noqa: E402
from trader_engine import engine as E  # noqa: E402
from trader_engine import status as ST  # noqa: E402
from trader_engine.state import StateStore  # noqa: E402

UTC = timezone.utc


def _eng(tmp_path, equity=1000.0):
    st = StateStore(":memory:", bot="learner")
    eng = object.__new__(E.Engine)
    eng.state, eng._c = st, Counter()
    eng.cfg = SimpleNamespace(mode="paper", path=lambda n: str(tmp_path / n))
    eng.clock = SimpleNamespace(now=lambda: datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc))      # motor saati (duvar saati yasak)

    class B:
        is_simulated = True

        def __init__(self):
            self.eq = equity

        def account(self):
            return SimpleNamespace(equity=self.eq, wallet=self.eq, ts=None)
    eng.broker = B()
    return eng


# ----------------------------------------------------------------------------- B1: equity zirvesi (donem basindan beri)
def test_equity_hwm_artar_dusmez_ve_dosyadan_surer(tmp_path):
    e = _eng(tmp_path)
    assert e._equity_hwm_guncelle(1000.0) == 1000.0
    assert e._equity_hwm_guncelle(1040.0) == 1040.0
    assert e._equity_hwm_guncelle(1010.0) == 1040.0                          # dusus zirveyi dusurmez
    assert e._equity_hwm_guncelle(None) == 1040.0 and e._equity_hwm_guncelle(float("nan")) == 1040.0
    e._equity_hwm_yaz(zorla=True)
    assert json.loads((tmp_path / "equity_hwm.json").read_text())["hwm"] == 1040.0
    e2 = _eng(tmp_path)                                                       # yeniden baslatma: zirve dosyadan okunur
    assert e2._equity_hwm_guncelle(1020.0) == 1040.0


def test_equity_hwm_kasa_sifirlamada_yeni_donem(tmp_path):
    e = _eng(tmp_path)
    e._equity_hwm_guncelle(1500.0)
    e._equity_hwm_donem("kasa-9", 2000.0)                                     # yeni donem: zirve = yeni bakiye
    assert e._equity_hwm == 2000.0 and json.loads((tmp_path / "equity_hwm.json").read_text()) == {"donem": "kasa-9", "hwm": 2000.0}
    e3 = _eng(tmp_path)
    with e3.state.tx():
        e3.state.kv_set("pano_baslangic", {"ts": "2026-12-02T01:00:00Z", "id": "kasa-10", "bakiye": 2000.0})
    assert e3._equity_hwm_guncelle(1990.0) == 1990.0                          # dosyadaki donem baska: eski zirve gecersiz, kasa ile yeniden baslar


def test_status_yazici_equity_hwm_alanini_tasir_ve_pano_okur():
    assert "equity_hwm" in P.STATUS_FIELDS
    src = (HERE.parents[1] / "src/trader_engine/status.py").read_text(encoding="utf-8")
    assert '"equity_hwm": f.get("equity_hwm")' in src
    assert '"equity_hwm": self._equity_hwm_guncelle' in (HERE.parents[1] / "src/trader_engine/engine.py").read_text(encoding="utf-8")


# ----------------------------------------------------------------------------- B2: gun basi anahtari TSI (Europe/Istanbul gece yarisi)
def test_gun_anahtari_tsi():
    assert E.gun_anahtari(datetime(2026, 12, 1, 20, 59, 59, tzinfo=UTC)) == "2026-12-01"
    assert E.gun_anahtari(datetime(2026, 12, 1, 21, 0, 0, tzinfo=UTC)) == "2026-12-02"                # 00:00 TSI
    assert E.gun_anahtari(datetime(2026, 12, 2, 2, 59, tzinfo=UTC)) == "2026-12-02" and E.gun_anahtari(datetime(2026, 12, 2, 3, 0, tzinfo=UTC)) == "2026-12-02"


def test_gun_basi_tsi_gece_yarisinda_yeni_anahtar_acar(tmp_path):
    e = _eng(tmp_path, equity=1000.0)
    with e.state.tx():
        e.state.kv_set("day_start_tz", "TSI")
        e.state.kv_set("day_start_date", "2026-12-01")
        e.state.kv_set("day_start:2026-12-01", 990.0)
    e.broker.eq = 1012.0
    e.ensure_day_start(datetime(2026, 12, 1, 21, 0, tzinfo=UTC))             # 00:00 TSI: yeni gun, UTC'de hala 1 Aralik
    assert e.state.kv_get("day_start_date") == "2026-12-02" and e.state.kv_get("day_start:2026-12-02") == 1012.0
    assert "day_start_missing" not in e.state.block_reasons()
    e.broker.eq = 1030.0
    e.ensure_day_start(datetime(2026, 12, 2, 0, 0, tzinfo=UTC))              # UTC gece yarisi artik gun degistirmez
    assert e.state.kv_get("day_start:2026-12-02") == 1012.0 and e.state.kv_get("day_start_date") == "2026-12-02"
    e.broker.eq = 1050.0
    e.ensure_day_start(datetime(2026, 12, 2, 21, 0, tzinfo=UTC))
    assert e.state.kv_get("day_start:2026-12-03") == 1050.0


def test_gun_basi_gece_yarisi_disinda_gecis_girisleri_kapatir_ve_gecis_kaydi_yoktur(tmp_path):
    e = _eng(tmp_path)
    with e.state.tx():
        e.state.kv_set("day_start_tz", "TSI")
        e.state.kv_set("day_start_date", "2026-12-01")
    e.ensure_day_start(datetime(2026, 12, 2, 6, 30, tzinfo=UTC))             # 09:30 TSI: gun basi anlik goruntusu kayip -> eski kural (giris kapali)
    assert "day_start_missing" in e.state.block_reasons()


def test_utc_anahtarindan_tsi_anahtarina_gecis_bir_kez_ve_girisleri_kapatmadan(tmp_path):
    """Eski (UTC) anahtarli durum: ilk calismada giris kapatilmaz; TSI gunu ayniysa mevcut deger korunur, farkliysa o anki kasa gun basi olur."""
    e = _eng(tmp_path)
    with e.state.tx():
        e.state.kv_set("day_start_date", "2026-12-02")                        # eski UTC anahtari (00:00Z'de yazilmis)
        e.state.kv_set("day_start:2026-12-02", 1000.0)
    e.broker.eq = 990.0
    e.ensure_day_start(datetime(2026, 12, 2, 9, 0, tzinfo=UTC))              # TSI gunu de 2 Aralik: deger korunur
    assert e.state.kv_get("day_start:2026-12-02") == 1000.0 and e.state.kv_get("day_start_tz") == "TSI" and "day_start_missing" not in e.state.block_reasons()
    e2 = _eng(tmp_path)
    with e2.state.tx():
        e2.state.kv_set("day_start_date", "2026-12-02")
        e2.state.kv_set("day_start:2026-12-02", 1000.0)
    e2.broker.eq = 985.0
    e2.ensure_day_start(datetime(2026, 12, 2, 22, 0, tzinfo=UTC))            # TSI: 3 Aralik 01:00 (UTC'de hala 2 Aralik)
    assert e2.state.kv_get("day_start_date") == "2026-12-03" and e2.state.kv_get("day_start:2026-12-03") == 985.0
    assert "day_start_missing" not in e2.state.block_reasons() and e2.state.kv_get("day_start_tz") == "TSI"


def test_kapi_gun_basi_tsi_anahtarini_okur():
    src = (HERE.parents[1] / "src/trader_engine/gates.py").read_text(encoding="utf-8")
    assert 'day = gun_anahtari(D)' in src and 'D.strftime("%Y-%m-%d")' not in src.split("def account_state")[1].split("def _ignore")[0]


# ----------------------------------------------------------------------------- B7: tek gunluk limit tabani (gun basi kasa x oran)
def test_toplu_sok_gunluk_limit_gun_basi_kasaya_gore():
    pos = [{"pair": "ETH/USDT", "side": "long", "qty": 1.0, "entry_price": 100.0, "stop": 95.0, "leverage": 3.0}]
    a = ST.hesapla(pos, 2050.98, gunluk_limit=0.2)
    b = ST.hesapla(pos, 2050.98, gunluk_limit=0.2, limit_baz=2055.71)
    assert a["gunluk_limit"]["usd"] == pytest.approx(410.2, abs=0.01)                                   # eski: equity x oran
    assert b["gunluk_limit"]["usd"] == pytest.approx(411.14, abs=0.01) and b["gunluk_limit"]["oran"] == 0.2    # yeni: gun basi x oran (pano ile ayni)
    assert b["gunluk_limit"]["kasa_yuzde"] == a["gunluk_limit"]["kasa_yuzde"]
    src = (HERE.parents[1] / "src/trader_engine/status.py").read_text(encoding="utf-8")
    assert 'limit_baz=(f or {}).get("day_start_equity")' in src


# ----------------------------------------------------------------------------- B6: yavas karar adimi kaydi / B9: minute_gaps notu
def test_yavas_karar_adimi_sayaci_ve_uyari(tmp_path, caplog):
    e = _eng(tmp_path)
    e._karar_suresi_kaydet(12.0)
    assert e._c["karar_adimi_yavas"] == 0 and e._son_karar_sn == 12.0
    with caplog.at_level("WARNING"):
        e._karar_suresi_kaydet(95.4)
    assert e._c["karar_adimi_yavas"] == 1 and e._son_karar_sn == 95.4 and "karar adimi 95" in caplog.text


def test_minute_gaps_notu_paper_brokerde():
    src = (HERE.parents[1] / "src/trader_engine/brokers/paper.py").read_text(encoding="utf-8")
    assert "kasa_sifirla" in src.split('self._ctr["minute_gaps"] += 1')[0][-900:]                      # sayac anlami kodda aciklanir (hata degil, bilgi sayaci)
