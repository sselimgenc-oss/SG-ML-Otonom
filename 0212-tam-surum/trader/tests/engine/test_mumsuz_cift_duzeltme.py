"""107 cift sonrasi 'son sirada kalan isteğe bagli cift mum almiyor' duzeltmesi: es zamanli dakika cekimi, acik pozisyonlu
isteğe bagli cifti bekleme, panel fiyat yedegi, kasa sifirlama zorla kapatma. Sahte ag/saat; gercek uyku yok."""
from __future__ import annotations

import logging
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from test_engine_01_spec import Resp, dt
from test_engine_04_spec import mkpos, put_pos
from test_kasa_sifirla import T0, _motor
from trader_engine import engine as E
from trader_engine.bars import to_ms
from trader_engine.clock import SimClock
from trader_engine.marketdata.feed import Feed, FeedConfig
from trader_engine.marketdata.rest_public import ExchangeBan
from trader_engine.marketdata.store import MarketStore
from trader_engine.state import StateStore
from trader_engine.types import MinuteBar


# ------------------------------------------------------------------ 1) feed: es zamanli dakika cekimi
class _Rest:
    """Esik kadar es zamanli istek gelmeden donmeyen sahte istemci (sirali cekim burada zaman asimina dusurdu)."""

    def __init__(self, n_conc, ban_on=None):
        self.barrier = threading.Barrier(n_conc, timeout=5.0)
        self.threads, self.calls, self.ban_on = set(), [], ban_on
        self.lock = threading.Lock()

    def used_weight(self):
        return 0

    def _rows(self, sym, tf, limit):
        with self.lock:
            self.calls.append((sym, tf))
            self.threads.add(threading.get_ident())
        if tf != "1m":
            return []
        if self.ban_on == sym:
            raise ExchangeBan("418", http=418, retry_after_s=30)
        m = to_ms(dt(2026, 12, 1, 12, 6))
        return [[m, "100", "101", "99", "100.5", "1", m + 59_999, "0", 0, "0", "0", "0"]]

    def klines(self, sym, tf, limit=5):
        if tf == "1m" and self.ban_on is None:
            self.barrier.wait()
        return self._rows(sym, tf, limit)

    def mark_price_klines(self, sym, tf, limit=5):
        return self._rows(sym, tf, limit)


def _feed(tmp_path, pairs, optional, rest, workers=6):
    clock = SimClock(dt(2026, 12, 1, 12, 7, 10))
    store = MarketStore(str(tmp_path / "m.sqlite"))
    cfg = FeedConfig(pairs=tuple(pairs), optional_pairs=tuple(optional), db_path=str(tmp_path / "m.sqlite"),
                     lock_path=str(tmp_path / "l"), status_path=str(tmp_path / "s.json"), minute_fetch_workers=workers)
    f = Feed(cfg, rest, store, clock)
    f._started = True
    return f, store, clock


def test_feed_es_zamanli_cekim_tum_ciftleri_bir_turda_yazar(tmp_path):
    pairs = [f"P{i:03d}/USDT" for i in range(24)]
    rest = _Rest(n_conc=6)                                   # 6 es zamanli istek olmadan bariyer asilmaz -> sirali kod basarisiz olur
    f, store, _ = _feed(tmp_path, pairs, pairs[12:], rest)
    f.run_once()
    m = to_ms(dt(2026, 12, 1, 12, 6))
    for p in pairs:
        for kind in ("last", "mark"):
            assert store.last_open_ms(kind, p, "1m") == m, (p, kind)
    assert len(rest.threads) > 1                              # ag cagrilari birden cok is parcaciginda
    first = [c[0] for c in rest.calls if c[1] == "1m"][:6]
    assert all(s[:4] in {p[:4] for p in pairs[:12]} for s in first)    # zorunlu ciftler once siralanir (bariyer ilk 6'yi birlikte tutar)


def test_feed_ban_yukselir_ve_kalan_isler_atlanir(tmp_path):
    pairs = [f"P{i:03d}/USDT" for i in range(10)]
    rest = _Rest(n_conc=1, ban_on="P000USDT")
    f, store, clock = _feed(tmp_path, pairs, (), rest, workers=1)
    t0 = clock.now()
    tick = f.run_once()
    assert tick.banned and f._c["bans"] == 1                  # ExchangeBan run_once'a ulasti
    assert (clock.now() - t0).total_seconds() >= 30           # ban uykusu hala Clock.sleep ile
    assert store.last_open_ms("last", "P005/USDT", "1m") is None   # ban sonrasi kalan cekimler yazilmadi


def test_feed_ban_havuzda_da_yukselir(tmp_path):
    pairs = [f"P{i:03d}/USDT" for i in range(10)]
    rest = _Rest(n_conc=1, ban_on="P003USDT")
    f, _, _ = _feed(tmp_path, pairs, (), rest)
    assert f.run_once().banned


# ------------------------------------------------------------------ 2) motor: acik pozisyonlu istege bagli cifti bekle
def _wait_engine(tmp_path, with_position):
    A, B, C = "AAA/USDT", "BBB/USDT", "CCC/USDT"
    eng = object.__new__(E.Engine)
    st = StateStore(":memory:", bot="learner")
    eng.state, eng._c = st, Counter()
    eng.cfg = SimpleNamespace(pairs=[A, B, C], optional_pairs=(B, C), minute_wait_s=40.0, mode="paper")
    eng._stop, eng._last_now = False, None
    eng.step_tf = "1h"
    eng.broker = SimpleNamespace(is_simulated=True, open_orders=lambda pair=None: [])
    eng._block, eng._set_clock = lambda *a, **k: None, lambda *a, **k: None
    cur = T0
    for p in (A, B, C):
        with st.tx():
            st.set_cursor(p, "minute", cur)
    steps = []
    bar = MinuteBar(A, T0 + timedelta(minutes=0), 60, 1, 1, 1, 1, None, None, None, None)
    step = SimpleNamespace(ts=T0 + timedelta(minutes=1), bars={A: bar})
    eng.view = SimpleNamespace(step_seconds=lambda: 60, minute_steps=lambda pairs, a, b: iter([step]),
                               last_closed_minute=lambda p: T0 + timedelta(minutes=1))
    def proc(s):
        steps.append(s)
        eng._stop = True                                              # tek adim yeter (imlec ilerletilmez)
    eng.process_step = proc
    if with_position:
        put_pos(st, mkpos(trade_id=1, pair=B, status="open"))
    return eng, steps, (A, B, C)


def test_motor_acik_pozisyonlu_istege_bagli_cifti_bekler(tmp_path):
    eng, steps, (A, B, C) = _wait_engine(tmp_path, with_position=True)
    assert eng._wait_pairs() == [A, B]
    end = T0 + timedelta(minutes=2)
    assert eng.advance_to(end + timedelta(seconds=30)) == 0 and steps == []        # B yok, 30 sn < 40: bekler
    assert eng.advance_to(end + timedelta(seconds=41)) >= 1 and steps               # 40 sn sonrasi isler (kilitlenmez)


def test_motor_pozisyonsuz_istege_bagli_cifti_beklemez(tmp_path):
    eng, steps, (A, B, C) = _wait_engine(tmp_path, with_position=False)
    assert eng._wait_pairs() == [A]
    assert eng.advance_to(T0 + timedelta(minutes=2, seconds=1)) >= 1 and steps


# ------------------------------------------------------------------ 3) panel yedegi
def test_status_mark_yedegi_depodaki_son_kapanisi_kullanir(tmp_path):
    B = "BBB/USDT"
    eng = object.__new__(E.Engine)
    st = StateStore(":memory:", bot="learner")
    put_pos(st, mkpos(trade_id=1, pair=B, status="open"))
    eng.state = st
    eng._last_marks = {}
    last = T0 + timedelta(minutes=7)
    bar = MinuteBar(B, last, 60, 9, 9, 9, 9.5, None, None, None, None)
    eng.view = SimpleNamespace(step_seconds=lambda: 60, last_closed_minute=lambda p: last,
                               minute_steps=lambda pairs, a, b: iter([SimpleNamespace(ts=last, bars={B: bar})]))
    assert eng._marks_with_fallback() == {B: (9.5, last + timedelta(seconds=60))}
    eng._last_marks = {B: (7.0, T0)}                                   # bellekteki deger onceliklidir
    assert eng._marks_with_fallback() == {B: (7.0, T0)}
    eng._last_marks = {}
    eng.view = SimpleNamespace(step_seconds=lambda: 60, last_closed_minute=lambda p: None, minute_steps=lambda *a: iter(()))
    assert eng._marks_with_fallback() == {}                             # veri hic yoksa uydurma yok


# ------------------------------------------------------------------ 4) kasa sifirlama: mumsuz cift
def _sifirla_motor(tmp_path, price):
    eng = _motor(tmp_path)
    last = T0 - timedelta(minutes=3)
    bars = {} if price is None else {"BTC/USDT": MinuteBar("BTC/USDT", last, 60, price, price, price, price, None, None, None, None)}
    eng.view = SimpleNamespace(step_seconds=lambda: 60, last_closed_minute=lambda p: None if price is None else last,
                               minute_steps=lambda pairs, a, b: iter([SimpleNamespace(ts=last, bars=bars)]))
    adv, ev = [], []
    eng.broker.advance = lambda bars, phase: adv.append((bars, phase))
    eng.broker.poll = lambda now: ["EV"]
    eng._handle_events = lambda evs, step, now: ev.append((evs, step))
    return eng, adv, ev


def test_kasa_sifirla_15dk_dolmayan_cikis_son_fiyattan_kapanir(tmp_path):
    eng, adv, ev = _sifirla_motor(tmp_path, 123.0)
    put_pos(eng.state, mkpos(trade_id=1, pair="BTC/USDT", setup="T1", trigger_tf="1h"))
    eng._kasa_sifirla_baslat(T0)
    assert eng.gonderilen == [(1, "manual")] and adv == []
    with eng.state.tx():
        eng._kasa_sifirla_ilerlet(T0 + timedelta(minutes=14))
    assert adv == []                                                    # 15 dk dolmadi: dokunma
    with eng.state.tx():
        eng._kasa_sifirla_ilerlet(T0 + timedelta(minutes=15))
    (bars, phase), = adv
    b = bars["BTC/USDT"]
    assert phase == "fills" and b.last_o == b.last_c == 123.0 and ev == [(["EV"], None)]   # normal dolum yolu (broker.advance + olaylar)
    assert eng._c["kasa_sifirla_zorla"] == 1


def test_kasa_sifirla_fiyat_yoksa_uydurmaz_kritik_log_bekler(tmp_path, caplog):
    eng, adv, ev = _sifirla_motor(tmp_path, None)
    put_pos(eng.state, mkpos(trade_id=1, pair="BTC/USDT", setup="T1", trigger_tf="1h"))
    eng._kasa_sifirla_baslat(T0)
    with caplog.at_level(logging.CRITICAL, logger="engine"), eng.state.tx():
        eng._kasa_sifirla_ilerlet(T0 + timedelta(minutes=30))
    assert adv == [] and ev == [] and eng._c["kasa_sifirla_zorla"] == 0
    assert any("bilinen fiyat YOK" in r.getMessage() for r in caplog.records)
    assert eng.state.kv_get("kasa_sifirla_bekleyen") is not None        # bekleme surer
