"""01.12 aksam sahip karari: tek seferlik KAGIT kasa sifirlama (ML1 ogrenmesi korunur, defter silinmez).
Tek sefer; tekrar acilista uygulanmaz; ML1 bu kapanislari gormez; bakiye 1000; pano baslangici; canli desteklemez."""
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
from panel_support import STD_LEARNER, mkledger  # noqa: E402
from test_engine_04_spec import mkpos, put_pos  # noqa: E402

from trader_core import ledger as L  # noqa: E402
from trader_core import panel_data as P  # noqa: E402
from trader_core import risk_ladder as RL  # noqa: E402
from trader_engine import engine as E  # noqa: E402
from trader_engine.config import ConfigError, load_cli_config  # noqa: E402
from trader_engine.ml1_ogren import Ml1Ogrenici  # noqa: E402
from trader_engine.state import StateStore  # noqa: E402

CONFIG = HERE.parents[1] / "config"
T0 = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)


def _json(n):
    return json.loads((CONFIG / n).read_text(encoding="utf-8"))


class _Broker:
    is_simulated = True

    def __init__(self):
        self.wallet = 1234.5
        self.kayit = []

    def kasa_ayarla(self, b):
        self.wallet = float(b)
        self.kayit.append(b)


class _Ogren:
    haric: set


def _motor(tmp_path, ks=None, state=None, ladder_rows=True):
    st = state or StateStore(":memory:", bot="learner")
    eng = object.__new__(E.Engine)
    eng.state, eng._c = st, Counter()
    eng.cfg = SimpleNamespace(mode="paper", kasa_sifirla=ks if ks is not None else {"id": "t1", "bakiye": 1000.0},
                              path=lambda n: str(tmp_path / n))
    eng.broker = _Broker()
    eng.ogren = SimpleNamespace(haric=set())
    eng.gonderilen = []
    eng._save_broker = lambda: st.kv_set("broker_snapshot", {"wallet": eng.broker.wallet})

    def submit(pos, reason, at, quote=False):
        eng.gonderilen.append((pos.trade_id, reason))
        with st.tx():
            st.update_position(pos.trade_id, status="closing", exit_reason=reason)
        return SimpleNamespace(status="submitted")
    eng._submit_exit = submit
    lg = RL.LadderLog(str(tmp_path / "risk_ladder.jsonl"))
    if ladder_rows:
        lg.append("initial", "engine:paper", T0 - timedelta(days=1), amount=1000.0, start_step=RL.LIVE_START_STEP)
        lg.append("peak", "engine:test", T0 - timedelta(hours=1), value=1500.0)
    eng.ladder = SimpleNamespace(log=lg, _loaded=True, _last_eval=T0)
    return eng


def _kapat_hepsi(st):
    with st.tx():
        for p in st.open_positions():
            st.update_position(p.trade_id, status="closed")


def test_tek_seferlik_akis_kapat_bekle_uygula(tmp_path):
    eng = _motor(tmp_path)
    st = eng.state
    put_pos(st, mkpos(trade_id=1, pair="BTC/USDT", setup="T1", trigger_tf="1h"))
    put_pos(st, mkpos(trade_id=2, pair="ETH/USDT", setup="T1", trigger_tf="1h"))
    eng._kasa_sifirla_baslat(T0)
    # 1) acik pozisyonlar ayri kodla degil defterin kabul ettigi 'manual' ile kapatilir; ML1 disi; giris kapali; henuz bakiye degismez
    assert eng.gonderilen == [(1, "manual"), (2, "manual")]
    assert st.kv_get("kasa_sifirla_haric") == [1, 2] and eng.ogren.haric == {1, 2}
    assert "kasa_sifirla" in st.block_reasons() and eng.broker.wallet == 1234.5 and st.kv_get("kasa_sifirla_uygulanan") is None
    with st.tx():
        eng._kasa_sifirla_ilerlet(T0 + timedelta(minutes=1))                  # kapanislar henuz dolmadi: bekler, yeniden gondermez
    assert len(eng.gonderilen) == 2 and eng.broker.wallet == 1234.5
    # 2) kapanislar doldu -> uygulanir
    _kapat_hepsi(st)
    with st.tx():
        eng._kasa_sifirla_ilerlet(T0 + timedelta(minutes=2))
    assert eng.broker.wallet == 1000.0 and st.kv_get("kasa_sifirla_uygulanan") == ["t1"] and st.kv_get("kasa_sifirla_bekleyen") is None
    assert "kasa_sifirla" not in st.block_reasons()
    assert st.kv_get("day_start:2026-12-01") == 1000.0 and st.kv_get("broker_snapshot") == {"wallet": 1000.0}
    # pano baslangici: sifirlama kapanislarindan SONRA
    pb = json.loads((tmp_path / "pano_baslangic.json").read_text())
    assert pb["id"] == "t1" and pb["bakiye"] == 1000.0 and pb["ts"] > "2026-12-01T20:02:00"
    assert L.pano_baslangic_oku(tmp_path / "ledger.sqlite") == datetime.fromisoformat(pb["ts"].replace("Z", "+00:00"))
    # risk merdiveni: taban 1000'e sifirlandi, eski gunluk yedekte (silinmedi), 800/600 kurallari ayni kod
    rows = eng.ladder.log.rows()
    assert len(rows) == 1 and rows[0]["kind"] == "initial" and rows[0]["amount"] == 1000.0 and rows[0]["note"] == "kasa_sifirla:t1"
    st_ = RL.fold(rows)
    assert st_.base == 1000.0 and st_.peak == 1000.0
    yedek = tmp_path / "risk_ladder.jsonl.kasa_sifirla-t1.bak"
    assert yedek.exists() and len(yedek.read_text().strip().splitlines()) == 2
    assert eng.ladder._loaded is False


def test_yeniden_acilista_uygulanmaz(tmp_path):
    eng = _motor(tmp_path)
    eng._kasa_sifirla_baslat(T0)                                              # acik pozisyon yok: hemen uygulanir
    assert eng.broker.wallet == 1000.0 and eng.state.kv_get("kasa_sifirla_uygulanan") == ["t1"]
    # sifirlamadan sonra kasa degisir, pozisyon acilir; ayni isaretle yeniden acilis
    eng.broker.wallet = 1100.0
    put_pos(eng.state, mkpos(trade_id=9, pair="SOL/USDT", setup="T1", trigger_tf="1h"))
    eng2 = _motor(tmp_path, state=eng.state, ladder_rows=False)
    eng2.broker.wallet = 1100.0
    eng2.ogren = SimpleNamespace(haric=set())
    eng2._kasa_sifirla_baslat(T0 + timedelta(hours=5))
    assert eng2.gonderilen == [] and eng2.broker.wallet == 1100.0 and eng2.broker.kayit == []
    assert eng2.state.kv_get("kasa_sifirla_uygulanan") == ["t1"] and "kasa_sifirla" not in eng2.state.block_reasons()
    # yeniden baslatmada ML1 disi kumesi kalici kvdan geri yuklenir
    assert eng2.ogren.haric == set()                                          # bu calismada haric tutulan yok
    with eng.state.tx():
        eng.state.kv_set("kasa_sifirla_haric", [5, 6])
    eng2._kasa_sifirla_baslat(T0 + timedelta(hours=6))
    assert eng2.ogren.haric == {5, 6}
    # yeni kimlik = yeni tek seferlik sifirlama
    eng3 = _motor(tmp_path, ks={"id": "t2", "bakiye": 500.0}, state=eng.state, ladder_rows=False)
    eng3.state.block_add("x")
    _kapat_hepsi(eng3.state)
    eng3._kasa_sifirla_baslat(T0 + timedelta(hours=7))
    assert eng3.broker.wallet == 500.0 and eng3.state.kv_get("kasa_sifirla_uygulanan") == ["t1", "t2"]


def test_isaret_yoksa_hicbir_sey_yapmaz(tmp_path):
    eng = _motor(tmp_path, ks={})
    put_pos(eng.state, mkpos(trade_id=1, pair="BTC/USDT", setup="T1", trigger_tf="1h"))
    eng._kasa_sifirla_baslat(T0)
    assert eng.gonderilen == [] and eng.broker.wallet == 1234.5 and eng.state.kv_get("kasa_sifirla_bekleyen") is None


def test_ml1_bu_kapanislari_gormez_diger_islemler_etiketlenir(tmp_path):
    lp = tmp_path / "ledger.sqlite"
    mkledger(lp, "learner", STD_LEARNER)
    led = L.open_ledger(str(lp), "learner", create=False, read_only=True, migrate=False)
    kap = {t.trade_id: t for t in led.list_closed_trades(limit=100)}
    assert 1 in kap and 2 in kap
    og = object.__new__(Ml1Ogrenici)
    og.ledger, og.kapali, og.sayac, og.haric = led, set(), Counter(), {1}
    yazilan = []
    og._ekle = lambda yol, rows: yazilan.append(rows[0])
    og._p = lambda n: n
    og.bekleyen = {}
    for tid in (1, 2):
        t = kap[tid]
        og.bekleyen[tid] = {"trade_id": tid, "decision_id": t.decision_id, "pair": t.pair, "side": t.side,
                            "decision_ts": t.entry_ts.isoformat() if getattr(t, "entry_ts", None) else "2026-11-14T00:00:00+00:00", "k": f"k{tid}"}
    try:
        og.topla(datetime(2026, 12, 2, tzinfo=timezone.utc))
    except Exception:  # noqa: BLE001 - etiketleme govdesi bu testin konusu degil; haric kolu ondan ONCE calisir
        pass
    assert {"trade_id": 1, "kapandi": "kasa_sifirla"} in yazilan
    assert 1 in og.kapali and 1 not in og.bekleyen and og.sayac["kapandi_kasa_sifirla"] == 1
    led.close()


def test_pano_ve_rapor_yalniz_yeni_donemi_gosterir_defter_silinmez(tmp_path):
    lp = tmp_path / "ledger.sqlite"
    mkledger(lp, "learner", STD_LEARNER)
    led = P.open_ledger_ro(str(lp), "learner")
    tum = led.list_closed_trades(limit=100)
    led.close()
    assert len(tum) == 5                                                       # pano_baslangic yok: filtre yok
    ts = sorted(t.exit_ts for t in tum)
    bas = ts[2] + timedelta(seconds=1)                                         # ilk 3 kapanis eski donem
    (tmp_path / "pano_baslangic.json").write_text(json.dumps({"ts": bas.strftime("%Y-%m-%dT%H:%M:%SZ"), "id": "t1", "bakiye": 1000.0}))
    led = P.open_ledger_ro(str(lp), "learner")
    yeni = led.list_closed_trades(limit=100)
    assert len(yeni) == 2 and all(t.exit_ts >= bas for t in yeni)
    assert len(led.list_closed_trades(since=ts[0], limit=100)) == 2            # eski since da baslangica kirpilir
    led.close()
    # motor/ML1 yolu (filtre acilmaz) tum gecmisi gorur: defter silinmedi
    raw = L.open_ledger(str(lp), "learner", create=False, read_only=True, migrate=False)
    assert len(raw.list_closed_trades(limit=100)) == 5
    raw.close()
    # bozuk dosya = filtre yok (asla firlatmaz)
    (tmp_path / "pano_baslangic.json").write_text("{bozuk")
    assert L.pano_baslangic_oku(lp) is None


def test_paper_broker_kasa_ayarla():
    from trader_engine.brokers.paper import PaperBroker, PaperConfig
    from trader_engine.errors import BrokerError
    b = object.__new__(PaperBroker)
    b._pos, b._wallet = {}, 1500.0
    b.kasa_ayarla(1000.0)
    assert b._wallet == 1000.0
    for kotu in (0, -1, float("nan")):
        with pytest.raises(BrokerError):
            b.kasa_ayarla(kotu)
    b._pos = {"BTC/USDT": object()}
    with pytest.raises(BrokerError):
        b.kasa_ayarla(1000.0)


def test_config_paper_isareti_var_canli_desteklemez():
    paper = load_cli_config(CONFIG, "learner", "paper")
    assert dict(paper.kasa_sifirla) == {}      # 01.12: isaret besleme duzeltmesine kadar geri cekildi (fiyatsiz pozisyon sifirlamayi kilitler)
    live = load_cli_config(CONFIG, "learner", "live")
    assert dict(live.kasa_sifirla) == {} and "kasa_sifirla" not in _json("engine.live.json")
    from trader_engine.config import _build_kasa_sifirla as B
    assert B(None, "live") == {} and B({"id": "a", "bakiye": 5}, "paper") == {"id": "a", "bakiye": 5.0}
    for mode in ("live", "testnet", "backtest"):
        with pytest.raises(ConfigError):
            B({"id": "a", "bakiye": 1000.0}, mode)
    for kotu in ({"id": "a"}, {"id": "", "bakiye": 1.0}, {"id": "a", "bakiye": 0}, {"id": "a", "bakiye": True},
                 {"id": "a", "bakiye": float("inf")}, {"id": "a", "bakiye": 1.0, "x": 1}, "x"):
        with pytest.raises(ConfigError):
            B(kotu, "paper")
