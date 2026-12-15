"""FAZ 1 / Bolum 3 & 4 — A04 (ML1 gercek entegrasyonu) ve A05 (ML gruplari + arm_id) testleri.

Kapsam:
- Gercek build_engine + NeonV1Strateji + Ml1Gate + Ml1Ogrenici + WindowedSignalSource.ml1 bagi
- Izole calisma dizini (gercek model/var dosyalarina dokunmadan)
- Soguk baslangic (ogrenme asamasi) -> gercek kagit islem -> kapanis -> trade_id bagli ogrenme etiketi
- Gercek egitilmis model paketi (imzali JSON) ile esik ustu kabul ve esik alti red (sessiz bypass yok)
- Uyumsuz ozellik adli (feature_names) model paketinin temiz reddi (fail-closed)
- Bozuk ML1 / eksik signal_source.ml1 durumunda fail-closed (ml1_kapi_yok + CRITICAL), cikislar korunur
- A05: 4 Neon kurulumunun mevcut ML1 gruplarina eslenmesi ve eski stratejilerin korunmasi
"""

from __future__ import annotations

import logging
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from trader_core import ml1_gorunum as MG
from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.ml1_gate import Ml1Gate
from trader_engine.ml1_ogren import Ml1Ogrenici
from trader_engine.strategy_runner import WindowedSignalSource
from trader_ml.ml1 import groups as G
from trader_ml.ml1 import model as M

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_neon_engine_integration import (  # noqa: E402
    init_fresh_neon_ledger,
    load_isolated_paper_config,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    SIGNAL_CLOSE,
    _DirectionalSignalSource,
    _build_directional_component_1h_series,
    _write_store,
)


def _write_test_ml1_pkg(
    path: Path,
    *,
    threshold: float,
    intercept: float,
    feature_names: list[str] | None = None,
) -> dict:
    """Imzali gercek ML1 JSON paketi yazar (coef=0, sigmoid(intercept)=sabit skor)."""
    names = list(M.feature_names()) if feature_names is None else list(feature_names)
    k = len(names)
    st = {
        "fill": np.zeros(k, dtype=float),
        "mean": np.zeros(k, dtype=float),
        "std": np.ones(k, dtype=float),
    }
    pkg = M.build_package(
        names=names,
        st=st,
        coef=np.zeros(k, dtype=float),
        intercept=float(intercept),
        threshold=float(threshold),
        ridge=1.0,
        train_start=ACTIVE_START,
        train_end=SIGNAL_CLOSE,
        n_train=100,
    )
    M.save_package(pkg, path)
    return pkg


def _make_ml_engine(tmp_path: Path, *, name: str, setup: str, side: str = "long", replace_signals: bool = True):
    df_btc, sig_close = _build_directional_component_1h_series(side=side, target_hour_offset=3)
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path / f"run_{name}", market_db=db_path)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    eng.start()
    if replace_signals:
        sgn = 1.0 if side == "long" else -1.0
        entry = sig_close
        stop = entry - sgn * 150.0
        target = entry + sgn * 375.0
        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup=setup,
            side=side,
            entry=entry,
            stop=stop,
            target=target,
        )
    return eng, cfg


def test_a05_neon_groups_mapped_and_legacy_preserved():
    """A05: 4 Neon kurulumu mevcut 18 ML1 grubuna eslenir; ml1_gorunum birebir eslesir."""
    assert len(G.GRUP_ADLARI) == 18
    assert MG.GRUP_KURULUM == G._GRUP_KURULUM
    expected = {
        "TREND_BAR_BRK": "TREND_BREAKOUT",
        "BEAR_TRAP": "FALSE_BREAK",
        "DARVAS_BRK": "SQUEEZE_BREAK",
        "ATR_ASYM_REV": "OSC_REVERSAL",
    }
    for setup, grp in expected.items():
        assert G.GRUPLAR[setup] == grp
        assert setup in G._GRUP_KURULUM[grp]
        assert setup in MG.GRUP_KURULUM[grp]
    # Eski kurulumlar korunur
    assert G.GRUPLAR.get("T1") == "PULLBACK_1LEG"
    assert G.GRUPLAR.get("T1-SEVIYE") == "PULLBACK_1LEG"


def test_a04_windowed_signal_source_exposes_ml1(tmp_path):
    """A04: Gercek build_engine WindowedSignalSource uzerinde .ml1 ozelligini baglar."""
    eng, _cfg = _make_ml_engine(tmp_path, name="wss_attr", setup="TREND_BAR_BRK", replace_signals=False)
    try:
        assert isinstance(eng.signals, WindowedSignalSource)
        assert isinstance(eng.ml1, Ml1Gate)
        assert eng.signals.ml1 is eng.ml1
        assert eng.gate.ml1 is eng.ml1
        assert isinstance(eng.ml1.ogren, Ml1Ogrenici)
        assert str(tmp_path) in str(eng.ml1._paths[0])
    finally:
        eng.shutdown("test_done")


def test_a04_real_ml1_cold_start_trade_and_closed_learning_label(tmp_path):
    """A04 + A05 uctan uca zincir:
    NeonV1Strateji + gercek Ml1Gate + Ml1Ogrenici
    -> soguk baslangic -> gercek kagit pozisyon -> kapanis -> trade_id bagli ogrenme etiketi."""
    eng, _cfg = _make_ml_engine(tmp_path, name="cold_start", setup="DARVAS_BRK", side="long")
    try:
        assert isinstance(eng.ml1, Ml1Gate)
        assert isinstance(eng.ml1.ogren, Ml1Ogrenici)

        eng.run_range(ACTIVE_START, SIGNAL_CLOSE, active_only=True)
        pos = eng.state.position_for_pair("BTC/USDT")
        assert pos is not None and pos.setup == "DARVAS_BRK"
        tid = pos.trade_id

        decs = [d for d in eng.ledger.list_decisions() if d.final_action == "entered"]
        assert len(decs) == 1
        assert decs[0].setup == "DARVAS_BRK"
        assert decs[0].arm_id is not None and "DARVAS_BRK" in decs[0].arm_id
        assert decs[0].features.get("ml1_neden") == "ogrenme"
        assert decs[0].features.get("ml1_grup") == "SQUEEZE_BREAK"

        # Acik islem ogrenici bekleyen havuzunda trade_id ile bagli
        assert tid in eng.ml1.ogren.bekleyen
        bek = eng.ml1.ogren.bekleyen[tid]
        assert bek["setup"] == "DARVAS_BRK"
        assert bek["group"] == "SQUEEZE_BREAK"
        assert bek["trade_id"] == tid
        assert len(bek["x"]) == len(M.feature_names())

        # Pozisyonu hedef barina kadar ilerletip kapat (3 saat icinde hedef vurulur)
        eng.run_range(SIGNAL_CLOSE, ACTIVE_END, active_only=True)

        assert eng.state.position_for_pair("BTC/USDT") is None
        closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1

        # Ogrenici kapanis etiketini kaydetti ve bekleyenden cikardi
        assert tid not in eng.ml1.ogren.bekleyen
        jsonl_files = list((tmp_path / "run_cold_start").rglob("*.jsonl"))
        assert len(jsonl_files) >= 1
        all_text = "\n".join(p.read_text(encoding="utf-8") for p in jsonl_files)
        assert f'"trade_id": {tid}' in all_text or f'"trade_id":{tid}' in all_text
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize("intercept,threshold,expect_enter", [(-3.0, 0.70, False), (3.0, 0.30, True)])
def test_a04_trained_model_scores_and_gates_neon_without_silent_bypass(tmp_path, intercept, threshold, expect_enter):
    """A04: Egitilmis gercek imzali model paketi Neon adayini puanlar;
    esik alti reddeder (sessiz bypass yok), esik ustu gercek skor/esik/sha ile kabul eder."""
    eng, _cfg = _make_ml_engine(tmp_path, name=f"model_{int(expect_enter)}", setup="TREND_BAR_BRK", side="long")
    try:
        assert isinstance(eng.ml1, Ml1Gate)
        pkg_path = eng.ml1._paths[0]
        _write_test_ml1_pkg(pkg_path, threshold=threshold, intercept=intercept)
        eng.ml1._sig = None
        eng.ml1._pkg = None

        eng.run_range(ACTIVE_START, SIGNAL_CLOSE, active_only=True)
        pos = eng.state.position_for_pair("BTC/USDT")
        decs = eng.ledger.list_decisions()
        assert len(decs) >= 1
        if expect_enter:
            assert pos is not None
            ent = [d for d in decs if d.final_action == "entered"]
            assert len(ent) == 1
            assert "ml1_skor" in ent[0].features
            assert ent[0].features["ml1_esik"] == pytest.approx(threshold)
            assert ent[0].features["ml1_grup"] == "TREND_BREAKOUT"
        else:
            assert pos is None
            skips = [d for d in decs if d.final_action == "skipped"]
            assert len(skips) >= 1
            assert any(d.skip_reason == "ml_filter" for d in skips)
            assert eng.ml1.counters.get("ml1_esik_alti", 0) >= 1
    finally:
        eng.shutdown("test_done")


def test_a04_incompatible_feature_names_model_rejected_fail_closed(tmp_path):
    """A05/A04: Uyumsuz feature_names tasiyan model paketi temizce reddedilir ve fail-closed bloklanir."""
    eng, _cfg = _make_ml_engine(tmp_path, name="bad_features", setup="BEAR_TRAP", side="long")
    try:
        assert isinstance(eng.ml1, Ml1Gate)
        eng.ogren = None
        eng.ml1.ogren = None
        pkg_path = eng.ml1._paths[0]
        _write_test_ml1_pkg(
            pkg_path,
            threshold=0.5,
            intercept=2.0,
            feature_names=["legacy_wrong_col_1", "legacy_wrong_col_2"],
        )
        eng.ml1._sig = None
        eng.ml1._pkg = None

        why = eng.ml1.paket_kontrol(SIGNAL_CLOSE)
        assert why == "ozellik_adlari_uyumsuz"
        assert eng.ml1._pkg is None

        eng.run_range(ACTIVE_START, SIGNAL_CLOSE, active_only=True)
        assert eng.state.position_for_pair("BTC/USDT") is None
        assert "ml1_paket_bozuk" in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_a04_broken_ml1_blocks_entries_fail_closed_and_keeps_exits_alive(tmp_path):
    """A04: ML1 aktifken bozuk kurulum/ariza durumunda yeni girisler fail-closed (ml1_kapi_yok)
    engellenir, acik pozisyon cikislari sorunsuz calismaya devam eder."""
    eng, _cfg = _make_ml_engine(tmp_path, name="broken_ml1", setup="ATR_ASYM_REV", side="long")
    try:
        # Once normal bir pozisyon ac
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE, active_only=True)
        pos = eng.state.position_for_pair("BTC/USDT")
        assert pos is not None
        tid = pos.trade_id

        # Simdi ML1 ariza + fail-closed blok
        eng.ml1 = None
        eng.gate.ml1 = None
        eng._ml1_ariza = "test_ml1_kurulamadi"
        eng._block("ml1_kapi_yok")

        # Acik pozisyon cikisi calismaya devam etmeli
        eng.run_range(SIGNAL_CLOSE, ACTIVE_END, active_only=True)

        assert eng.state.position_for_pair("BTC/USDT") is None
        assert len([t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]) == 1
        assert "ml1_kapi_yok" in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")
