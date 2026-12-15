"""T05 (A04, A05, R09) — Neon V1 ML1 entegrasyonu, grup cozumleme, arm_id ve dosya izolasyonu sozlesmesi.

Gercek paper profili (ml1.aktif=True, ml1.ogrenme.aktif=True) uzerinden:
- ML1 ayarlarinin etkin yapilandirmaya ulastigini,
- R09: TRADER_ML_RUNTIME_DIR ve paket_yolu dahil tum model/ogrenici dosya yollarinin tmp_path altina
  izole edildigini ve gercek calisma/model dizinlerine hicbir dosya yazilmadigini,
- A04 / R09: ML1 acikken ya (A) gercek Ml1Gate + Ml1Ogrenici + SignalSource baglantisinin kuruldugunu
  ya da (B) ML kaynakli acik yapilandirma/blokaj (ml1_kapi_yok vb.) ile yeni girislerin engellenip
  mevcut acik pozisyon yonetiminin surdugunu (sessiz bypass her durumda basarisiz),
- A05: 4 Neon kurulumunun ML1 grup cozumlemesini ve SignalRow.arm_id aktarimini,
- ML1 kapaliyken stratejinin bagimsiz calismasini sinar.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from trader_engine.clock import SimClock
from trader_engine.engine import build_engine, signal_source_class
from trader_engine.errors import ConfigError, FailClosed
from trader_engine.marketdata.sources import StoreSource
from trader_engine.ml1_gate import kos_paket_yolu
from trader_engine.strategies.neon_v1 import NeonV1Strateji
from trader_engine.strategy_runner import WindowedSignalSource
from trader_ml.ml1 import groups as ml_groups

from neon_test_support import (
    NEON_SETUPS,
    TRADER_ROOT,
    default_signal_params_dict,
    init_fresh_neon_ledger,
    inject_trend_bar_brk_signal,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
)

REAL_STARTUP_GATE = True

ACTIVE_START = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
ACTIVE_END = datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc)


def _snapshot_dir(path: Path) -> set[tuple[str, int, int]]:
    if not path.exists():
        return set()
    snap: set[tuple[str, int, int]] = set()
    for p in path.rglob("*"):
        if p.is_file():
            st = p.stat()
            snap.add((str(p.relative_to(path)), st.st_size, st.st_mtime_ns))
    return snap


def _setup_paper_market(tmp_path):
    pairs = ("BTC/USDT", "XAU/USDT")
    df_btc = make_1h_series(ACTIVE_END, 1300)
    df_btc = inject_trend_bar_brk_signal(df_btc, datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc))
    df_xau = make_1h_series(ACTIVE_END, 1300, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)
    db_path = tmp_path / "market.sqlite"
    populate_market_store(
        db_path,
        pairs,
        {"BTC/USDT": df_btc, "XAU/USDT": df_xau},
        active_start=ACTIVE_START,
        active_end=ACTIVE_END,
        now=ACTIVE_START,
    )
    return db_path


def test_paper_profile_enables_ml1_and_learner_in_effective_config(tmp_path, monkeypatch):
    """Kontrol + R09: Gercek paper profili ml1.aktif=True, ml1.ogrenme.aktif=True ve izole model yolu ile yuklenmeli."""
    ml_runtime = tmp_path / "ml_runtime"
    monkeypatch.setenv("TRADER_ML_RUNTIME_DIR", str(ml_runtime))

    cfg = load_isolated_paper_config(tmp_path)
    assert cfg.strategy == "neon_v1"
    assert isinstance(cfg.ml1, dict)
    assert cfg.ml1.get("aktif") is True
    assert cfg.ml1.get("ogrenme", {}).get("aktif") is True

    # R09: kos_paket_yolu() ve cfg.ml1['paket_yolu'] tmp_path altinda olmali
    assert str(kos_paket_yolu()).startswith(str(ml_runtime))
    assert str(cfg.ml1.get("paket_yolu", "")).startswith(str(ml_runtime))
    assert str(cfg.path("ml1_ogren")).startswith(str(tmp_path))


def test_ml1_enabled_on_paper_profile_must_connect_or_fail_loudly(tmp_path, monkeypatch):
    """A04 / R09: ml1.aktif=True iken ya (A) gercek ML baglantisi kurulmali ya da (B) ML kaynakli acik blokaj/hata olusmali.
    Sessiz bypass her durumda basarisiz olur; gercek model/var dizinlerine hicbir dosya yazilmaz."""
    ml_runtime = tmp_path / "ml_runtime"
    monkeypatch.setenv("TRADER_ML_RUNTIME_DIR", str(ml_runtime))

    real_models_dir = TRADER_ROOT / "var" / "learner" / "models"
    real_ogren_dir = TRADER_ROOT / "var" / "learner" / "ml1_ogren"
    before_models = _snapshot_dir(real_models_dir)
    before_ogren = _snapshot_dir(real_ogren_dir)

    db_path = _setup_paper_market(tmp_path)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    src_cls = signal_source_class(NeonV1Strateji())

    eng = None
    ml_startup_error: Exception | None = None
    try:
        try:
            eng = build_engine(cfg, clock=clock)
            eng.start()
        except (ConfigError, FailClosed) as exc:
            # Yalnizca ML kaynakli acik yapilandirma/fail-closed hatalari Dal B olarak kabul edilir
            msg = str(exc).lower()
            if any(tok in msg for tok in ("ml1", "ml_", "ml ", "kapi", "ogren")):
                ml_startup_error = exc
            else:
                raise

        if ml_startup_error is not None:
            # Dal B1: ML kaynakli acik durus
            return

        assert eng is not None
        branch_a_connected = (
            eng.ml1 is not None
            and eng.ogren is not None
            and hasattr(eng.signals, "ml1")
            and getattr(eng.signals, "ml1", None) is eng.ml1
        )
        block_reasons = set(eng.state.block_reasons())
        ml_blocks = {r for r in block_reasons if "ml1" in str(r).lower()}
        branch_b_safe_block = (
            bool(ml_blocks)
            and (eng._ml1_ariza is not None or eng.counters().get("ml1_kurulamadi", 0) > 0)
        )

        assert branch_a_connected or branch_b_safe_block, (
            f"Sessiz ML1 atlama (A04/R09): paper profilinde ml1.aktif=True olmasina ragmen "
            f"ne Dal A (eng.ml1={eng.ml1!r}, eng.ogren={eng.ogren!r}, SignalSource={src_cls.__name__}, "
            f"hasattr(signals,'ml1')={hasattr(eng.signals, 'ml1')}) "
            f"ne de Dal B (ml_blocks={sorted(ml_blocks)}, _ml1_ariza={eng._ml1_ariza!r}) saglandi"
        )
    finally:
        if eng is not None:
            eng.shutdown("test_done")
        assert _snapshot_dir(real_models_dir) == before_models, "Gercek model dizinine yazim yapildi!"
        assert _snapshot_dir(real_ogren_dir) == before_ogren, "Gercek ml1_ogren dizinine yazim yapildi!"


@pytest.mark.parametrize("setup", NEON_SETUPS)
def test_neon_setup_resolves_in_ml1_groups(setup):
    """A05: Her Neon kurulumu trader_ml.ml1.groups icinde gecerli bir gruba cozumlenmeli."""
    grp = ml_groups.group(setup)
    assert isinstance(grp, str) and len(grp) > 0


def test_neon_signal_row_propagates_arm_id(tmp_path):
    """A05: NeonV1Strateji sinyal urettiginde SignalRow.arm_id bos/None birakilmamali."""
    db_path = _setup_paper_market(tmp_path)
    view = StoreSource(db_path)
    try:
        strat = NeonV1Strateji()
        src = WindowedSignalSource(view, strat)
        params = default_signal_params_dict()
        params["trigger_tf"] = "1h"

        D = datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc)
        fr = src.frame("BTC/USDT", D, params, version_id=1)
        assert fr.status == "ok" and fr.last is not None
        assert fr.last.signal is True, f"Beklenen sentetik Neon sinyali uretilmedi: {fr.last}"
        assert fr.last.setup in NEON_SETUPS
        assert fr.last.arm_id is not None and fr.last.arm_id != "", (
            f"SignalRow.arm_id aktarilmadi (A05): setup={fr.last.setup!r}, arm_id={fr.last.arm_id!r}"
        )
    finally:
        view.close()


def test_ml1_disabled_allows_neon_engine_to_run_independently(tmp_path, monkeypatch):
    """Kontrol + R09: ml1.aktif=False ve ml1.ogrenme.aktif=False iken Neon motoru ML olmadan temiz baslamali."""
    monkeypatch.setenv("TRADER_ML_RUNTIME_DIR", str(tmp_path / "ml_runtime"))
    db_path = _setup_paper_market(tmp_path)
    cfg = load_isolated_paper_config(
        tmp_path,
        market_db=db_path,
        ml1_override={"aktif": False, "ogrenme": {"aktif": False}},
    )
    init_fresh_neon_ledger(cfg)
    assert cfg.ml1.get("aktif") is False
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        assert eng.ml1 is None
        assert eng.ogren is None
        assert eng.strategy.info.name == "neon_v1"
    finally:
        eng.shutdown("test_done")
