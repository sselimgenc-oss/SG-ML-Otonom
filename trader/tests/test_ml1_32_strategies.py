"""Adım 3 doğrulaması: faz_f_ml1_shadow.py 32 strateji desteği, F01–F26, --save-model ve score_features_from_model."""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz_f_ml1_shadow as f1  # noqa: E402
from trader_engine.instruments import (  # noqa: E402
    AssetClass,
    InstrumentMetadata,
    InstrumentType,
    QuoteCurrency,
)
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import CANDIDATE_IDS, FEATURE_IDS_R21, FROZEN_8_SPECS, compute_r21_features  # noqa: E402

UTC = timezone.utc


def _write_test_universe(path: Path) -> Path:
    payload = {
        "schema": "universe/2",
        "is_fixture": False,
        "instruments": [
            {
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "symbol": "BTCUSDT",
                "provider_symbol": "BTCUSDT",
                "asset_class": "crypto",
                "instrument_type": "crypto_spot",
                "exchange": "BINANCE",
                "quote_currency": "USDT",
                "exchange_timezone": "UTC",
                "calendar_id": "CRYPTO_24_7",
                "tick_size": 0.01,
                "lot_size": 0.001,
                "minimum_quantity": 0.001,
                "contract_multiplier": 1.0,
                "shortable": True,
                "has_funding": False,
                "trading_session": "CONTINUOUS_24_7",
                "benchmark_id": "BTC",
                "sector": "CRYPTO",
                "active": True,
                "is_fixture": False,
            },
            {
                "instrument_id": "BINANCE:ETHUSDT:SPOT",
                "symbol": "ETHUSDT",
                "provider_symbol": "ETHUSDT",
                "asset_class": "crypto",
                "instrument_type": "crypto_spot",
                "exchange": "BINANCE",
                "quote_currency": "USDT",
                "exchange_timezone": "UTC",
                "calendar_id": "CRYPTO_24_7",
                "tick_size": 0.01,
                "lot_size": 0.001,
                "minimum_quantity": 0.001,
                "contract_multiplier": 1.0,
                "shortable": True,
                "has_funding": False,
                "trading_session": "CONTINUOUS_24_7",
                "benchmark_id": "BTC",
                "sector": "CRYPTO",
                "active": True,
                "is_fixture": False,
            },
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _generate_multi_tf_bars(
    instrument_id: str,
    *,
    start: datetime = datetime(2025, 1, 1, 0, 0, tzinfo=UTC),
    n_days: int = 280,
    seed_offset: float = 0.0,
) -> list[MarketBar]:
    """Klasik ve çekirdek stratejilerde sinyal üreten deterministik 1h/4h/1d/1w barları."""
    bars: list[MarketBar] = []

    def _gen_series(
        tf_name: str,
        count: int,
        step_delta: timedelta,
        base_start: datetime,
        start_price: float,
    ) -> list[MarketBar]:
        out: list[MarketBar] = []
        price = start_price
        for i in range(count):
            open_ts = base_start + step_delta * i
            close_ts = open_ts + step_delta
            if close_ts >= SWING_HOLDOUT_START:
                break
            cyc = i % 36
            if cyc < 10:
                step = -0.35
            elif cyc < 18:
                step = 0.95
            elif cyc < 28:
                step = 0.22
            else:
                step = 0.45 * math.sin(i / 5.0)
            o = price
            c = max(15.0, o + step + 0.25 * math.sin(i / 3.0))
            wick = 0.75 if cyc not in (9, 10, 11) else 0.20
            h = max(o, c) + wick + (0.6 if cyc in (12, 13, 14) else 0.05)
            l = min(o, c) - wick - (0.45 if cyc in (8, 9) else 0.05)
            vol = 600.0 + (2200.0 if cyc in (11, 12, 13, 14) else 90.0 * (i % 5))
            out.append(
                MarketBar(
                    instrument_id=instrument_id,
                    provider="synthetic",
                    timeframe=tf_name,
                    open_ts=open_ts,
                    close_ts=close_ts,
                    available_ts=close_ts,
                    open=round(o, 4),
                    high=round(h, 4),
                    low=round(l, 4),
                    close=round(c, 4),
                    volume=vol,
                    currency="USDT",
                )
            )
            price = c
        return out

    # 1h, 4h, 1d ve 1w için yeterli ısınma ve sinyal üreten kompakt seriler (tümü < 2026-05-01)
    bars.extend(_gen_series("1h", 300, timedelta(hours=1), start + timedelta(days=120), 100.0 + seed_offset))
    bars.extend(_gen_series("4h", 300, timedelta(hours=4), start + timedelta(days=60), 100.0 + seed_offset))
    bars.extend(_gen_series("1d", n_days, timedelta(days=1), start, 90.0 + seed_offset))
    bars.extend(
        _gen_series(
            "1w",
            90,
            timedelta(days=7),
            start - timedelta(days=280),
            70.0 + seed_offset,
        )
    )
    return bars


def _build_synthetic_db(tmp_path: Path) -> tuple[Path, Path]:
    uni_path = _write_test_universe(tmp_path / "universe.json")
    db_path = tmp_path / "bars.sqlite"
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    try:
        db.upsert_bars(_generate_multi_tf_bars("BINANCE:BTCUSDT:SPOT", seed_offset=0.0))
        db.upsert_bars(_generate_multi_tf_bars("BINANCE:ETHUSDT:SPOT", seed_offset=20.0))
    finally:
        db.close()
    return uni_path, db_path


def test_resolve_strategies_supports_frozen_candidates_and_groups() -> None:
    default_list, default_group = f1.resolve_strategies("S05A,S03A")
    assert default_list == ["S05A", "S03A"]
    assert default_group == "default_s05a_s03a"

    short_cand, g_short = f1.resolve_strategies("C10,C14,S03A,C08")
    full_cand, g_full = f1.resolve_strategies("C10_KELTNER_BO,C14_VCP_MINERVINI,S03A,C08_MACD_ZERO_PB")
    assert short_cand == full_cand
    assert short_cand == [
        "C10_KELTNER_BO",
        "C14_VCP_MINERVINI",
        "S03A",
        "C08_MACD_ZERO_PB",
    ]
    assert g_short == "custom"
    assert g_full == "custom"

    main5_list, main5_group = f1.resolve_strategies("main5")
    assert main5_group == "main5"
    assert len(main5_list) == 5
    assert [f1.short_strategy_id(s) for s in main5_list] == ["C10", "C14", "C16", "C20", "C08"]

    ms_list, ms_group = f1.resolve_strategies("main_shadow")
    assert ms_group == "main_shadow"
    assert len(ms_list) == 17
    assert len(set(ms_list)) == 17

    all32_list, all32_group = f1.resolve_strategies("all32")
    assert all32_group == "all32"
    assert len(all32_list) == 32
    assert len(set(all32_list)) == 32
    assert set(FROZEN_8_SPECS.keys()).issubset(set(all32_list))
    assert set(CANDIDATE_IDS).issubset(set(all32_list))

    with pytest.raises(ValueError):
        f1.resolve_strategies("")
    with pytest.raises(ValueError):
        f1.resolve_strategies("NONEXISTENT_STRAT")


def test_build_labeled_dataset_and_model_roundtrip_core_and_candidates(tmp_path: Path) -> None:
    uni_path, db_path = _build_synthetic_db(tmp_path)
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    instruments = [
        InstrumentMetadata(
            instrument_id="BINANCE:BTCUSDT:SPOT",
            symbol="BTCUSDT",
            provider_symbol="BTCUSDT",
            asset_class=AssetClass.CRYPTO,
            instrument_type=InstrumentType.CRYPTO_SPOT,
            exchange="BINANCE",
            quote_currency=QuoteCurrency.USDT,
            exchange_timezone="UTC",
            calendar_id="CRYPTO_24_7",
            tick_size=0.01,
            lot_size=0.001,
            minimum_quantity=0.001,
            contract_multiplier=1.0,
            shortable=True,
            has_funding=False,
            trading_session="CONTINUOUS_24_7",
            benchmark_id="BTC",
            sector="CRYPTO",
        ),
        InstrumentMetadata(
            instrument_id="BINANCE:ETHUSDT:SPOT",
            symbol="ETHUSDT",
            provider_symbol="ETHUSDT",
            asset_class=AssetClass.CRYPTO,
            instrument_type=InstrumentType.CRYPTO_SPOT,
            exchange="BINANCE",
            quote_currency=QuoteCurrency.USDT,
            exchange_timezone="UTC",
            calendar_id="CRYPTO_24_7",
            tick_size=0.01,
            lot_size=0.001,
            minimum_quantity=0.001,
            contract_multiplier=1.0,
            shortable=True,
            has_funding=False,
            trading_session="CONTINUOUS_24_7",
            benchmark_id="BTC",
            sector="CRYPTO",
        ),
    ]

    try:
        samples = f1.build_labeled_dataset(
            db,
            db_path,
            instruments,
            strategies=["C10", "C14", "S03A", "C08", "C11", "C17", "S01A"],
            estimated_cost_bps=24.0,
        )
    finally:
        db.close()

    assert len(samples) >= 8
    seen_strats = {s.strategy_id for s in samples}
    # Hem çekirdek (S03A / S01A) hem aday stratejiler sinyal üretmeli
    assert any(s.startswith("S") for s in seen_strats)
    assert any(s.startswith("C") for s in seen_strats)

    for s in samples:
        assert s.decision_ts < SWING_HOLDOUT_START
        assert s.exit_ts is None or s.exit_ts < SWING_HOLDOUT_START
        assert set(s.features.keys()) == set(FEATURE_IDS_R21)
        # Harici veri gerektiren özellikler sahte değer almamalı -> None kalmalı
        for ext_fid in ("F10", "F13", "F14", "F23", "F24"):
            assert s.features[ext_fid] is None
        # Barlardan hesaplanan temel özellikler mevcut olmalı
        assert s.features["F01"] is not None
        assert s.features["F03"] is not None
        assert s.features["F17"] is not None

    # CLI akışı + --save-model doğrulaması
    model_path = tmp_path / "var" / "learner" / "ml1_ogren" / "model_32.json"
    report_json = tmp_path / "report.json"
    report_md = tmp_path / "summary.md"

    report = f1.main(
        [
            "--universe",
            str(uni_path),
            "--db",
            str(db_path),
            "--strategies",
            "C10,C14,S03A,C08,C11,C17,S01A",
            "--n-folds",
            "3",
            "--purge-days",
            "2",
            "--save-model",
            str(model_path),
            "--report-json",
            str(report_json),
            "--report-md",
            str(report_md),
        ]
    )

    assert report_json.exists()
    assert report_md.exists()
    assert model_path.exists()

    rep_loaded = json.loads(report_json.read_text(encoding="utf-8"))
    assert rep_loaded["holdout_lock_cutoff_utc"] == "2026-05-01T00:00:00Z"
    assert rep_loaded["strategy_group"] == "custom"
    assert rep_loaded["strategy_scope"]["count"] == 7
    assert rep_loaded["saved_model_path"] == str(model_path)
    md_text = report_md.read_text(encoding="utf-8")
    assert "Strateji Grubu / Kapsamı" in md_text
    assert "Kaydedilen Model" in md_text

    model_dict = json.loads(model_path.read_text(encoding="utf-8"))
    assert model_dict["schema"] == "ml1_l2_logistic/1"
    assert model_dict["trained"] is True
    assert model_dict["holdout_lock_cutoff_utc"] == "2026-05-01T00:00:00Z"
    assert len(model_dict["feature_columns"]) == len(model_dict["weights"])
    assert len(model_dict["feature_columns"]) > 0
    assert isinstance(model_dict["standardizer"], dict)

    # score_features_from_model tüm örneklerde [0.0, 1.0] aralığında olmalı
    for s in samples:
        score = f1.score_features_from_model(s.features, model_dict)
        assert score is not None
        assert 0.0 <= score <= 1.0
        assert math.isfinite(score)

    # predict_proba ile birebir sayısal uyum doğrulaması
    sample0 = samples[0]
    std_map = model_dict["standardizer"]
    x_vec = []
    for col in model_dict["feature_columns"]:
        if col.endswith("__is_missing"):
            base_fid = col[: -len("__is_missing")]
            x_vec.append(1.0 if sample0.features.get(base_fid) is None else 0.0)
        else:
            st = std_map[col]
            raw_v = sample0.features.get(col)
            used_v = st["median"] if raw_v is None else float(raw_v)
            x_vec.append((used_v - st["mean"]) / st["scale"])
    w_arr = np.array([model_dict["intercept"], *model_dict["weights"]], dtype=np.float64)
    expected_prob = float(f1.predict_proba(np.array([x_vec], dtype=np.float64), w_arr)[0])
    actual_prob = f1.score_features_from_model(sample0.features, model_dict)
    assert actual_prob is not None
    assert math.isclose(actual_prob, expected_prob, rel_tol=1e-9, abs_tol=1e-9)


def test_main5_and_all32_cli_smoke(tmp_path: Path) -> None:
    uni_path, db_path = _build_synthetic_db(tmp_path)
    for group_kw, expected_n in (("main5", 5), ("all32", 32)):
        rep_json = tmp_path / f"{group_kw}.json"
        rep_md = tmp_path / f"{group_kw}.md"
        model_path = tmp_path / f"{group_kw}_model.json"
        report = f1.main(
            [
                "--universe",
                str(uni_path),
                "--db",
                str(db_path),
                "--strategies",
                group_kw,
                "--n-folds",
                "2",
                "--save-model",
                str(model_path),
                "--report-json",
                str(rep_json),
                "--report-md",
                str(rep_md),
            ]
        )
        assert report["strategy_group"] == group_kw
        assert report["strategy_scope"]["count"] == expected_n
        assert len(report["strategies"]) == expected_n
        assert model_path.exists()


def test_score_features_from_model_safe_missing_and_edge_cases() -> None:
    # FeatureVectorR21 ile uyumlu sentetik model
    t0 = datetime(2025, 6, 1, tzinfo=UTC)
    samples = []
    for i in range(16):
        is_win = (i % 2) == 0
        feats = {fid: None for fid in FEATURE_IDS_R21}
        feats["F01"] = 1.5 if is_win else -1.2
        feats["F02"] = 12.0 if is_win else 2.0
        feats["F03"] = 0.8 if is_win else -0.5
        feats["F07"] = (0.4 if is_win else -0.1) if (i % 4 != 0) else None
        feats["F11"] = 0.5  # sabit (std=0) özellik testi
        samples.append(
            f1.LabeledSample(
                signal_id=f"C10|TEST|4h|{i}",
                instrument_id="BINANCE:BTCUSDT:SPOT",
                strategy_id="C10_KELTNER_BO",
                timeframe="4h",
                direction="long",
                decision_ts=t0 + timedelta(days=i),
                exit_ts=t0 + timedelta(days=i + 1),
                net_r=1.5 if is_win else -1.0,
                y=1 if is_win else 0,
                features=feats,
            )
        )

    model = f1.fit_and_build_model_artifact(samples, strategies=["C10_KELTNER_BO"], strategy_group="custom")
    assert model["trained"] is True
    assert "F07__is_missing" in model["feature_columns"]
    assert model["standardizer"]["F11"]["std"] == 0.0
    assert model["standardizer"]["F11"]["scale"] == 1.0

    # Kısmi eksik + NaN/Inf/bool/string değerlerle güvenli skorlama
    partial_feats = {
        "F01": 1.4,
        "F02": None,
        "F03": float("nan"),
        "F07": float("inf"),
        "F11": True,
        "F12": "trending",
    }
    score_partial = f1.score_features_from_model(partial_feats, model)
    assert score_partial is not None
    assert 0.0 <= score_partial <= 1.0

    # FeatureVectorR21 nesnesini doğrudan skorlayabilmeli
    closes = [100.0 + 0.3 * i for i in range(60)]
    fv = compute_r21_features(
        signal_id="SIG|1",
        instrument_id="BINANCE:BTCUSDT:SPOT",
        timeframe="4h",
        direction="long",
        decision_ts=t0,
        opens=closes,
        highs=[c + 1.0 for c in closes],
        lows=[c - 1.0 for c in closes],
        closes=closes,
        volumes=[1000.0] * 60,
        initial_stop=closes[-1] - 2.0,
    )
    score_fv = f1.score_features_from_model(fv, model)
    assert score_fv is not None
    assert 0.0 <= score_fv <= 1.0

    # Tamamen boş / tümü eksik / bozuk model -> güvenli None
    assert f1.score_features_from_model({}, model) is None
    assert f1.score_features_from_model({fid: None for fid in FEATURE_IDS_R21}, model) is None
    assert f1.score_features_from_model(None, model) is None
    assert f1.score_features_from_model(partial_feats, None) is None
    assert f1.score_features_from_model(partial_feats, {}) is None
    assert f1.score_features_from_model(partial_feats, {"trained": False}) is None
    assert f1.score_features_from_model(partial_feats, {**model, "weights": []}) is None


def test_holdout_bars_never_leak_into_dataset_or_model(tmp_path: Path) -> None:
    uni_path, db_path = _build_synthetic_db(tmp_path)
    # Holdout (>= 2026-05-01) barlarını ham sqlite bağlantısıyla ekle ve kilit tarafından reddedildiğini doğrula
    con = sqlite3.connect(str(db_path))
    try:
        for tf, step_h in (("4h", 4), ("1d", 24), ("1w", 168)):
            for k in range(30):
                ots = SWING_HOLDOUT_START + timedelta(hours=k * step_h)
                cts = ots + timedelta(hours=step_h)
                con.execute(
                    """
                    INSERT OR REPLACE INTO market_bars (
                        instrument_id, timeframe, open_ts, close_ts, available_ts, provider,
                        open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "BINANCE:BTCUSDT:SPOT",
                        tf,
                        ots.isoformat(),
                        cts.isoformat(),
                        cts.isoformat(),
                        "synthetic",
                        200.0 + k,
                        205.0 + k,
                        198.0 + k,
                        203.0 + k,
                        5000.0,
                        "USDT",
                        "raw",
                        1,
                        "[]",
                    ),
                )
        con.commit()
    finally:
        con.close()

    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    meta = SimpleNamespace(
        instrument_id="BINANCE:BTCUSDT:SPOT",
        tick_size=0.01,
        shortable=True,
        asset_class=AssetClass.CRYPTO,
    )
    try:
        samples = f1.build_labeled_dataset(
            db,
            db_path,
            [meta],
            strategies=["C10", "S03A", "C08"],
            estimated_cost_bps=24.0,
        )
    finally:
        db.close()

    assert all(s.decision_ts < SWING_HOLDOUT_START for s in samples)
    assert all(s.exit_ts is None or s.exit_ts < SWING_HOLDOUT_START for s in samples)
