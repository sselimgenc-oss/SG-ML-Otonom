"""01.12 sahip karari: `ledger_errors` artisinda son neden + yer sayilari bellekte tutulur; ml/durum.json `ledger_hata`."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from types import SimpleNamespace

from trader_engine import engine as EN


def _motor(ledger=None, state=None):
    e = object.__new__(EN.Engine)
    e._c = Counter()
    e._ledger_son = None
    e._ledger_yer = Counter()
    e.ledger = ledger
    e.state = state
    e.clock = SimpleNamespace(now=lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
    return e


class _Bozuk:
    def record_decision(self, ev):
        raise OSError("disk dolu " + "x" * 400)


def test_hata_yok_iken_alan_yok():
    assert _motor()._ledger_hata_durum() == {}


def test_skip_karari_hatasi_kaydedilir():
    e = _motor(ledger=_Bozuk())
    out = SimpleNamespace(event=object(), code="c", mark_decided=False)
    e._record_skip("BTC/USDT", None, out)
    e._record_skip("BTC/USDT", None, out)
    d = e._ledger_hata_durum()["ledger_hata"]
    assert e._c["ledger_errors"] == 2
    assert d["son"]["yer"] == "skip_karari" and d["son"]["hata"].startswith("OSError: disk dolu") and len(d["son"]["hata"]) == 200
    assert d["son"]["ts"].endswith("+00:00") and d["yer_sayilari"] == {"skip_karari": 2}
    json.dumps(d)


def test_outbox_hatasi_ve_yer_sayilari():
    class St:
        def drain_outbox(self, led):
            raise RuntimeError("boom")
    e = _motor(state=St())
    e._post_commit()
    e._ledger_hata_kaydet("entered_karari", ValueError("v"))
    d = e._ledger_hata_durum()["ledger_hata"]
    assert d["son"]["yer"] == "entered_karari" and d["yer_sayilari"] == {"outbox": 1, "entered_karari": 1} and e._c["ledger_errors"] == 1


def test_kaydet_asla_firlatmaz():
    e = _motor()
    e._ledger_yer = None                               # bozuk durum bile dongu kirmaz
    e._ledger_hata_kaydet("x", RuntimeError("a"))
