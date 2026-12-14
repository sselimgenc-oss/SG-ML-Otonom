"""Statik strateji kayit defteri (05 §13.2). Ad yalniz bu sozlukten cozulur; yapilandirma/CLI/ortam/ledger'dan gelen
hicbir dize modul yuklemek icin kullanilmaz."""
from __future__ import annotations

import re
from collections.abc import Mapping

from .base import Strategy, StrategyError
from .bos import NAME as _BOS_NAME, make_bos
from .neon_v1 import NAME as _NEON_NAME, make_neon_v1

__all__ = ["StrategyError", "list_strategies", "get_strategy", "parse_label", "make_label", "register", "ARCHIVED_STRATEGIES", "is_archived_strategy"]

# FAZ A Bolum 2: Neon stratejileri aktif gelistirme kapsamindan cikarildi; gecmis arastirma olarak korunur.
ARCHIVED_STRATEGIES: frozenset[str] = frozenset({_NEON_NAME})

def is_archived_strategy(name: str) -> bool:
    return isinstance(name, str) and name in ARCHIVED_STRATEGIES

# Stratejiler acikca bu kayit defterine eklenir; dinamik modul yuklemesi yoktur.
_FACTORIES: dict = {_BOS_NAME: make_bos, _NEON_NAME: make_neon_v1}
_NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,39}")
_LABEL_RE = re.compile(r"strategy:([a-z][a-z0-9_]{0,39})@(\S+)")
DEFAULT_NAME = _BOS_NAME


def register(name: str, factory) -> None:
    """Yeni strateji fabrikasi ekler (kod icinde, acikca; dinamik modul yuklemesi yoktur)."""
    if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
        raise StrategyError("bad_name", f"gecersiz strateji adi: {name!r}")
    if name in _FACTORIES:
        raise StrategyError("duplicate_strategy", f"strateji zaten kayitli: {name!r}")
    _FACTORIES[name] = factory


def list_strategies() -> tuple[str, ...]:
    return tuple(_FACTORIES)


def get_strategy(name: str, *, mode: str | None = None, arms=None) -> Strategy:
    if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
        raise StrategyError("bad_name", f"gecersiz strateji adi: {name!r}")
    f = _FACTORIES.get(name)
    if f is None:
        raise StrategyError("unknown_strategy", f"bilinmeyen strateji {name!r}; izinli: {list_strategies()}")
    s = f()
    if arms:                                              # cok kurulumlu (bilesik) stratejiler `set_arms` sunar; digerleri reddeder
        if not hasattr(s, "set_arms"):
            raise StrategyError("arms_not_supported", f"{name} cok kurulumlu degil (arms={list(arms)!r})")
        s.set_arms(arms)
    if mode == "signal_only" and is_archived_strategy(name):
        raise StrategyError("archived_strategy", f"arsivlenmis strateji ({name!r}) signal_only modunda varsayilan aktif strateji olamaz")
    if mode == "paper" and not s.info.paper_allowed:
        raise StrategyError("paper_not_allowed", f"{name} yalniz backtest/capraz dogrulama icindir")
    return s


def make_label(name: str, version: str) -> str:
    return f"strategy:{name}@{version}"


def parse_label(reason: str | None) -> tuple[str, str | None]:
    """param_versions.reason -> (ad, surum|None). Etiket yoksa eski varsayilan: price_action_v1."""
    m = _LABEL_RE.match(reason or "")
    if m is None:
        return DEFAULT_NAME, None
    return m.group(1), m.group(2)


def check_param_keys(strategy: Strategy, params: Mapping) -> None:
    want = {p.name for p in strategy.info.param_specs}
    if set(params) != want:
        raise StrategyError("ledger_incompatible",
                            f"parametre anahtarlari uyusmuyor: eksik={sorted(want - set(params))} fazla={sorted(set(params) - want)}")
