"""FAZ 1 / GOREV 004B-1 — Motor ornegine ozel, dogrulanmis ve salt-okunur cikis politikasi birim testleri.

Kapsanan 18 madde:
 1. Dort Neon setup'in eksiksiz tanimlanmasi.
 2. Dort setup'in `target` olmasi.
 3. Dordunde de zaman stopunun `None` olmasi.
 4. Bilinmeyen setup (tanimsiz vs time_stop=None ayrimi).
 5. Eksik setup tanimi.
 6. Gecersiz mode.
 7. Gecersiz zaman stopu degerleri (0, negatif, bool, float, str, trail+time_stop).
 8. Gecerli pozitif zaman stopu.
 9. Degistirilemez politika nesnesi (`ExitPolicySpec`).
10. Degistirilemez politika koleksiyonu (`ExitPolicyResolver` ve `specs`).
11. Kaynak mapping degisikliginden etkilenmeme.
12. Iki bagimsiz cozumleyici.
13. Ayni setup icin farkli stratejilerde farkli politika tasiyabilme.
14. BOS stratejisinin bos setup destegi.
15. Yinelenen / celisen tanimlarin reddi.
16. Global `position_manager._EXIT_REGISTRY`'nin degismemesi.
17. Mevcut custom `ExitPolicy` protokolunun korunmasi.
18. Yeni politika altyapisinin sinyal hesaplamasini degistirmemesi.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pandas as pd
import pytest

from trader_engine import position_manager as PM
from trader_engine.exit_policies import ExitPolicyError, ExitPolicyResolver, ExitPolicySpec
from trader_engine.position_manager import ExitContext, ExitDecision
from trader_engine.strategies.base import ExitPolicy, StrategyContext, StrategyInfo
from trader_engine.strategies.bos import BosStrateji
from trader_engine.strategies.neon_v1 import DEFAULT_EXIT_POLICIES, SETUPS as NEON_SETUPS, NeonV1Strateji

from neon_test_support import default_signal_params_dict, make_1h_series


def _dummy_info(name: str, version: str, setups: tuple[str, ...]) -> StrategyInfo:
    return StrategyInfo(
        name=name,
        version=version,
        setups=setups,
        timeframes=("trigger", "4h"),
        allowed_trigger_tfs=("1h",),
        warmup_bars={"1h": 20, "4h": 20},
        window_bars={"1h": 50, "4h": 50},
        min_contiguous={"trigger": 10, "4h": 10},
        param_specs=(),
        paper_allowed=True,
    )


# ------------------------------------------------------------------ 1-3. Neon V1 varsayilan cikis politikalari
def test_neon_four_setups_completely_defined_target_without_time_stop():
    """1-3: Dort Neon setup eksiksiz tanimli, hepsi target ve hepsinde time_stop_bars=None."""
    strat = NeonV1Strateji()
    resolver = ExitPolicyResolver.from_strategy(strat)

    assert resolver.strategy_name == "neon_v1"
    assert resolver.strategy_version == "1.0"
    assert set(resolver.setups) == set(NEON_SETUPS)
    assert len(resolver) == 4

    for setup in ("BEAR_TRAP", "ATR_ASYM_REV", "TREND_BAR_BRK", "DARVAS_BRK"):
        assert resolver.has(setup) is True
        assert setup in resolver
        spec = resolver.require(setup)
        assert spec == ExitPolicySpec(mode="target", time_stop_bars=None)
        assert resolver.mode_of(setup) == "target"
        assert resolver.time_stop_of(setup) is None


# ------------------------------------------------------------------ 4. Bilinmeyen setup vs time_stop=None ayrimi
def test_unknown_setup_distinct_from_defined_time_stop_none():
    """4: Tanimli+time_stop=None (DARVAS_BRK) ile tanimsiz (UNKNOWN) acikca ayrilir."""
    resolver = ExitPolicyResolver.from_strategy(NeonV1Strateji())

    # Tanimli fakat zaman stopu kapali
    assert resolver.has("DARVAS_BRK") is True
    assert resolver.get("DARVAS_BRK") == ExitPolicySpec(mode="target", time_stop_bars=None)
    assert resolver.mode_of("DARVAS_BRK") == "target"
    assert resolver.time_stop_of("DARVAS_BRK") is None

    # Tanimsiz
    for unknown in ("UNKNOWN", "NON_EXISTENT", "", None):
        assert resolver.has(unknown) is False
        assert resolver.get(unknown) is None
        assert resolver.mode_of(unknown) is None
        with pytest.raises(ExitPolicyError) as exc_req:
            resolver.require(unknown)
        assert exc_req.value.code == "missing_exit_policy"
        with pytest.raises(ExitPolicyError) as exc_ts:
            resolver.time_stop_of(unknown)
        assert exc_ts.value.code == "missing_exit_policy"


# ------------------------------------------------------------------ 5. Eksik setup tanimi
def test_missing_setup_policy_raises_visible_error():
    """5: Stratejinin bildirdigi setup'lardan biri eksikse validate_coverage / from_strategy hata verir."""
    class _IncompleteStrategy:
        info = _dummy_info("incomplete_s", "1.0", ("SETUP_A", "SETUP_B"))

        def default_exit_policies(self) -> Mapping[str, ExitPolicySpec]:
            return {"SETUP_A": ExitPolicySpec(mode="target", time_stop_bars=None)}

    with pytest.raises(ExitPolicyError) as exc:
        ExitPolicyResolver.from_strategy(_IncompleteStrategy())
    assert exc.value.code == "missing_setup_policies"
    assert "SETUP_B" in str(exc.value)

    partial = ExitPolicyResolver.from_strategy(_IncompleteStrategy(), require_complete=False)
    assert partial.has("SETUP_A") is True
    assert partial.has("SETUP_B") is False
    with pytest.raises(ExitPolicyError) as exc2:
        partial.validate_coverage(("SETUP_A", "SETUP_B"))
    assert exc2.value.code == "missing_setup_policies"


# ------------------------------------------------------------------ 6. Gecersiz mode
@pytest.mark.parametrize("bad_mode", ["", " ", "stop", "TARGET", "TRAIL", "market", None, 123, True])
def test_invalid_exit_mode_rejected(bad_mode):
    """6: Bilinmeyen, bos veya string disi mode reddedilir."""
    with pytest.raises(ExitPolicyError) as exc:
        ExitPolicySpec(mode=bad_mode, time_stop_bars=None)  # type: ignore[arg-type]
    assert exc.value.code == "invalid_exit_mode"


# ------------------------------------------------------------------ 7. Gecersiz zaman stopu degerleri
@pytest.mark.parametrize(
    "bad_ts, expected_code",
    [
        (0, "invalid_time_stop_value"),
        (-1, "invalid_time_stop_value"),
        (-48, "invalid_time_stop_value"),
        (True, "invalid_time_stop_type"),
        (False, "invalid_time_stop_type"),
        (1.0, "invalid_time_stop_type"),
        (48.5, "invalid_time_stop_type"),
        ("48", "invalid_time_stop_type"),
        ("none", "invalid_time_stop_type"),
    ],
)
def test_invalid_time_stop_values_rejected(bad_ts, expected_code):
    """7a: 0, negatif, bool (True/False), float ve string time_stop_bars reddedilir."""
    with pytest.raises(ExitPolicyError) as exc:
        ExitPolicySpec(mode="target", time_stop_bars=bad_ts)  # type: ignore[arg-type]
    assert exc.value.code == expected_code


def test_trail_mode_rejects_time_stop_consistent_with_contract():
    """7b: Trail kipinde zaman stopu yoktur; pozitif deger dahi reddedilir, yalniz None gecerlidir."""
    ok_trail = ExitPolicySpec(mode="trail", time_stop_bars=None)
    assert ok_trail.mode == "trail" and ok_trail.time_stop_bars is None

    with pytest.raises(ExitPolicyError) as exc:
        ExitPolicySpec(mode="trail", time_stop_bars=48)
    assert exc.value.code == "trail_time_stop_not_allowed"


# ------------------------------------------------------------------ 8. Gecerli pozitif zaman stopu
@pytest.mark.parametrize("bars", [1, 12, 48, 240])
def test_valid_positive_time_stop_for_target(bars):
    """8: Target kipinde pozitif integer time_stop_bars kabul edilir."""
    spec = ExitPolicySpec(mode="target", time_stop_bars=bars)
    resolver = ExitPolicyResolver.from_entries({"R1": spec})
    assert resolver.mode_of("R1") == "target"
    assert resolver.time_stop_of("R1") == bars


# ------------------------------------------------------------------ 9-10. Degistirilemezlik
def test_policy_spec_and_resolver_are_immutable():
    """9-10: Hem ExitPolicySpec hem ExitPolicyResolver ve specs haritasi degistirilemez."""
    spec = ExitPolicySpec(mode="target", time_stop_bars=None)
    with pytest.raises(FrozenInstanceError):
        spec.mode = "trail"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        spec.time_stop_bars = 10  # type: ignore[misc]

    resolver = ExitPolicyResolver.from_strategy(NeonV1Strateji())
    with pytest.raises(FrozenInstanceError):
        resolver.strategy_name = "hacked"  # type: ignore[misc]
    with pytest.raises(TypeError):
        resolver.specs["NEW_SETUP"] = spec  # type: ignore[index]
    with pytest.raises(TypeError):
        del resolver.specs["BEAR_TRAP"]  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        DEFAULT_EXIT_POLICIES["NEW_SETUP"] = spec  # type: ignore[index]


# ------------------------------------------------------------------ 11. Kaynak mapping izolasyonu
def test_source_mapping_mutation_does_not_affect_resolver():
    """11: Kaynak sozluk sonradan degistirildiginde olusturulan cozumleyici etkilenmez."""
    src = {
        "BEAR_TRAP": ExitPolicySpec(mode="target", time_stop_bars=None),
        "DARVAS_BRK": ExitPolicySpec(mode="target", time_stop_bars=24),
    }
    resolver = ExitPolicyResolver.from_entries(src, strategy_name="s1", strategy_version="1.0")

    src["BEAR_TRAP"] = ExitPolicySpec(mode="trail", time_stop_bars=None)
    src["INJECTED"] = ExitPolicySpec(mode="target", time_stop_bars=5)
    del src["DARVAS_BRK"]

    assert resolver.require("BEAR_TRAP") == ExitPolicySpec(mode="target", time_stop_bars=None)
    assert resolver.require("DARVAS_BRK") == ExitPolicySpec(mode="target", time_stop_bars=24)
    assert resolver.has("INJECTED") is False
    assert len(resolver) == 2


# ------------------------------------------------------------------ 12-13. Bagimsiz cozumleyiciler & farkli stratejiler
def test_two_independent_resolvers_and_same_setup_different_strategies():
    """12-13: Iki cozumleyici tamamen bagimsizdir ve ayni setup farkli stratejilerde farkli politika tasiyabilir."""
    r_strat_a = ExitPolicyResolver.from_entries(
        {"SHARED_BRK": ExitPolicySpec(mode="target", time_stop_bars=None)},
        strategy_name="strat_a",
        strategy_version="1.0",
    )
    r_strat_b = ExitPolicyResolver.from_entries(
        {"SHARED_BRK": ExitPolicySpec(mode="trail", time_stop_bars=None)},
        strategy_name="strat_b",
        strategy_version="2.0",
    )
    r_strat_c = ExitPolicyResolver.from_entries(
        {"SHARED_BRK": ExitPolicySpec(mode="target", time_stop_bars=16)},
        strategy_name="strat_c",
        strategy_version="1.1",
    )

    assert r_strat_a.require("SHARED_BRK") == ExitPolicySpec(mode="target", time_stop_bars=None)
    assert r_strat_b.require("SHARED_BRK") == ExitPolicySpec(mode="trail", time_stop_bars=None)
    assert r_strat_c.require("SHARED_BRK") == ExitPolicySpec(mode="target", time_stop_bars=16)
    assert r_strat_a != r_strat_b != r_strat_c


# ------------------------------------------------------------------ 14. BOS stratejisi bos setup destegi
def test_bos_strategy_empty_setups_supported():
    """14: BOS stratejisinin bos setup listesi gecerlidir ve default_exit_policies olmadan calisir."""
    bos = BosStrateji()
    assert bos.info.setups == ()
    assert not hasattr(bos, "default_exit_policies")

    resolver = ExitPolicyResolver.from_strategy(bos)
    assert resolver.strategy_name == "bos"
    assert resolver.strategy_version == "0"
    assert len(resolver) == 0
    assert resolver.setups == ()
    resolver.validate_coverage(())


# ------------------------------------------------------------------ 15. Yinelenen / celisen tanimlarin reddi
def test_duplicate_and_conflicting_definitions_rejected():
    """15: Ayni veya celisen yinelenen setup tanimlari sessizce ezilmez, hata uretir."""
    spec_t = ExitPolicySpec(mode="target", time_stop_bars=None)
    spec_tr = ExitPolicySpec(mode="trail", time_stop_bars=None)

    # Ayni setup'in yinelenmesi (ayni spec)
    with pytest.raises(ExitPolicyError) as exc_dup:
        ExitPolicyResolver.from_entries([("BEAR_TRAP", spec_t), ("BEAR_TRAP", spec_t)])
    assert exc_dup.value.code == "duplicate_setup_policy"

    # Ayni setup'in celisen spec ile yinelenmesi
    with pytest.raises(ExitPolicyError) as exc_conf:
        ExitPolicyResolver.from_entries([("BEAR_TRAP", spec_t), ("BEAR_TRAP", spec_tr)])
    assert exc_conf.value.code == "conflicting_setup_policy"

    # merge sirasinda celisen/yinelenen tanim
    r1 = ExitPolicyResolver.from_entries({"BEAR_TRAP": spec_t})
    r2 = ExitPolicyResolver.from_entries({"BEAR_TRAP": spec_tr})
    with pytest.raises(ExitPolicyError) as exc_merge:
        ExitPolicyResolver.merge(r1, r2)
    assert exc_merge.value.code == "conflicting_setup_policy"


# ------------------------------------------------------------------ 16. Global _EXIT_REGISTRY izolasyonu
def test_global_exit_registry_unchanged():
    """16: Yeni cozumleyici ve Neon tanimlari global position_manager._EXIT_REGISTRY'yi degistirmez."""
    before = dict(PM._EXIT_REGISTRY)

    strat = NeonV1Strateji()
    _ = strat.default_exit_policies()
    resolver = ExitPolicyResolver.from_strategy(strat)
    for setup in NEON_SETUPS:
        assert resolver.mode_of(setup) == "target"
        assert PM.exit_mode_of(setup) is None

    after = dict(PM._EXIT_REGISTRY)
    assert after == before
    for setup in NEON_SETUPS:
        assert setup not in PM._EXIT_REGISTRY


# ------------------------------------------------------------------ 17. Mevcut custom ExitPolicy protokolunun korunmasi
def test_legacy_custom_exit_policy_protocol_preserved():
    """17: Custom ExitPolicy.evaluate(...) donduren strateji geriye donuk uyumlu kalir."""
    class _CustomExitPolicy:
        def evaluate(self, pos, ctx: ExitContext | None) -> ExitDecision:
            return ExitDecision("none", None, None, None)

    class _LegacyCustomStrategy:
        info = _dummy_info("legacy_custom", "1.0", ("C_SETUP",))

        def validate_params(self, m: Mapping) -> Mapping:
            return m

        def compute(self, ctx: StrategyContext) -> pd.DataFrame:
            return pd.DataFrame()

        def post_filter(self, row: pd.Series, ctx: StrategyContext) -> pd.Series:
            return row

        def exit_policy(self) -> ExitPolicy | None:
            return _CustomExitPolicy()

    strat = _LegacyCustomStrategy()
    pol = strat.exit_policy()
    assert pol is not None
    assert pol.evaluate(None, None) == ExitDecision("none", None, None, None)  # type: ignore[arg-type]

    # NeonV1Strateji.exit_policy() halen None dondurur (deklaratif arayuzle karistirilmaz)
    assert NeonV1Strateji().exit_policy() is None


# ------------------------------------------------------------------ 18. Sinyal hesaplamasinin degismemesi
def test_exit_policy_infrastructure_does_not_alter_neon_signals():
    """18: default_exit_policies ve ExitPolicyResolver, NeonV1Strateji.compute() ciktisini degistirmez."""
    end = datetime(2026, 3, 11, 10, 0, tzinfo=timezone.utc)
    df_1h = make_1h_series(end, 400, base_price=10000.0, drift_per_bar=0.4, bar_range=90.0)
    df_4h = df_1h.resample("4h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    ).dropna()

    ctx = StrategyContext(
        pair="BTC/USDT",
        D=end,
        tf="1h",
        params=default_signal_params_dict(),
        bars={"1h": df_1h, "4h": df_4h},
    )

    s1 = NeonV1Strateji()
    out_before = s1.compute(ctx)

    resolver = ExitPolicyResolver.from_strategy(s1)
    assert len(resolver) == 4
    out_after = s1.compute(ctx)

    pd.testing.assert_frame_equal(out_before, out_after, check_exact=True)
    # Farkli bir ornekte de birebir ayni deterministik cikti
    out_fresh = NeonV1Strateji().compute(ctx)
    pd.testing.assert_frame_equal(out_before, out_after, check_exact=True)
    pd.testing.assert_frame_equal(out_before, out_fresh, check_exact=True)
