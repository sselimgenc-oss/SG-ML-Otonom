"""Bos strateji (sifirdan baslangic): hicbir kurulum ve sinyal uretmez. Motorun strateji arayuzunu (base.Strategy) saglar ki motor
SIFIR stratejiyle kalkip calissin (aday yok = giris yok; cikislar, risk, kill switch, mutabakat aynen calisir). Yeni stratejiler
`registry.register` ile eklenir; bu sinif onlarin yerine gecmez, yalniz varsayilan 'strateji yok' durumudur."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

import pandas as pd

from trader_core import ledger as L
from trader_core import signals as S

from .. import arm_guard as AG
from ..bars import STARTUP_BARS, STARTUP_BARS_4H, WINDOW_4H, WINDOW_TRIGGER
from .base import ExitPolicy, ParamSpec, StrategyContext, StrategyInfo

NAME = "bos"


def _param_specs() -> tuple[ParamSpec, ...]:
    out = []
    for name, d in L.PARAM_SPECS.items():
        lesson = name in L.LESSON_PARAMS
        out.append(ParamSpec(
            name=name, kind="float" if d["kind"] == "float" else "choice",
            lo=d.get("lo"), hi=d.get("hi"), choices=d.get("choices"), default=getattr(S.DEFAULT_SIGNAL_PARAMS, name),
            lesson_adjustable=lesson,
            lesson_bounds=tuple(L.LESSON_BOUNDS_DEFAULT[name]) if lesson else None,
            step=L.LESSON_STEP[name] if lesson else None,
            scope=tuple(L.LESSON_SCOPE[name]) if lesson else None))
    return tuple(out)


class BosStrateji:
    def __init__(self) -> None:
        self.counters: Counter = Counter()
        self.info = StrategyInfo(
            name=NAME, version="0", setups=(), timeframes=("trigger", "4h"), allowed_trigger_tfs=("1h",),
            warmup_bars={"1h": STARTUP_BARS["1h"], "15m": STARTUP_BARS["15m"], "4h": STARTUP_BARS_4H},
            window_bars={"1h": WINDOW_TRIGGER["1h"], "15m": WINDOW_TRIGGER["15m"], "4h": WINDOW_4H},
            min_contiguous={"trigger": 20, "4h": 150}, param_specs=_param_specs(), paper_allowed=True)

    def label(self) -> str:
        return f"strategy:{self.info.name}@{self.info.version}"

    def validate_params(self, m: Mapping) -> Mapping:
        p = S.SignalParams.from_mapping(m)
        if p.trigger_tf not in self.info.allowed_trigger_tfs:
            raise ValueError(f"trigger_tf {p.trigger_tf!r} bu strateji icin izinli degil: {self.info.allowed_trigger_tfs}")
        return m

    def compute(self, ctx: StrategyContext) -> pd.DataFrame:
        params = S.SignalParams.from_mapping(ctx.params)
        reg = AG.regime_series(ctx.bars["4h"], params.regime_params())
        sig, _, _ = AG.core_signals(ctx.bars[ctx.tf], reg, params)
        return sig

    def post_filter(self, row: pd.Series, ctx: StrategyContext) -> pd.Series:
        return row

    def exit_policy(self) -> ExitPolicy | None:
        return None


def make_bos() -> BosStrateji:
    return BosStrateji()
