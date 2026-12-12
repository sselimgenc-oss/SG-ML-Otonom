from __future__ import annotations

from types import SimpleNamespace

import pytest

from trader_engine.engine import _paper_pair_universe_check
from trader_engine.errors import EngineExit


class _State:
    def __init__(self, positions=(), orders=()):
        self._positions = list(positions)
        self._orders = list(orders)

    def open_positions(self):
        return self._positions

    def unresolved_orders(self):
        return self._orders


def _config(mode="paper"):
    return SimpleNamespace(mode=mode, pairs=("BTC/USDT", "XAU/USDT"))


def test_paper_universe_transition_rejects_open_position_outside_new_pairs():
    state = _State(positions=[SimpleNamespace(pair="ETH/USDT")])
    with pytest.raises(EngineExit, match="paper_state_outside_pair_universe") as exc:
        _paper_pair_universe_check(_config(), state)
    assert exc.value.code == 8


def test_paper_universe_transition_rejects_unresolved_order_outside_new_pairs():
    state = _State(orders=[SimpleNamespace(pair="SOL/USDT")])
    with pytest.raises(EngineExit, match="SOL/USDT") as exc:
        _paper_pair_universe_check(_config(), state)
    assert exc.value.code == 8


def test_universe_transition_guard_is_paper_only():
    state = _State(positions=[SimpleNamespace(pair="ETH/USDT")])
    _paper_pair_universe_check(_config("live"), state)
