"""Faz 5 — Bot Disi Gercek Strateji Eleme Raporu (Offline CLI) testleri."""
from __future__ import annotations

import json
import math
import os
import sqlite3
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

import strategy_selection_report as R
from trader_core.ledger import DecisionEvent, TradeEntry, TradeExit, open_ledger

UTC = timezone.utc
REPO_ROOT = Path(__file__).resolve().parent.parent
STRATEGIES_JSON = REPO_ROOT / "config" / "paper_strategies.json"

PARAMS = {
    "range_width_atr": 4.0,
    "vol_ratio_max": 1.5,
    "edge_zone_atr": 0.25,
    "pullback_ema": 50,
    "stop_buffer_atr": 0.3,
    "trail_atr": 3.0,
    "range_target_frac": 0.75,
    "rr_min": 1.5,
    "trigger_tf": "1h",
}


class _FixedClock:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


def _record_closed_trade(
    led: Any,
    *,
    trade_id: int,
    setup: str,
    pair: str,
    bar_ts: datetime,
    exit_ts: datetime,
    r_target: float,
    side: str = "long",
    features: dict[str, Any] | None = None,
    entry_price: float = 100.0,
    stop_dist: float = 5.0,
    qty: float = 10.0,
) -> int:
    """Gercek trader_core.ledger uzerinden hedef r_multiple ureten kapali islem yazar."""
    planned_stop = entry_price - stop_dist if side == "long" else entry_price + stop_dist
    exit_price = (
        entry_price + r_target * stop_dist
        if side == "long"
        else entry_price - r_target * stop_dist
    )
    feats: dict[str, Any] = {
        "atr_1h": stop_dist,
        "atr_4h": stop_dist * 1.5,
        "stop_dist_atr": 1.0,
    }
    if features:
        feats.update(features)

    ev = DecisionEvent(
        bar_close_ts=bar_ts,
        trigger_tf="1h",
        pair=pair,
        side=side,
        setup=setup,
        regime="trend_up" if side == "long" else "trend_down",
        atr_ratio=0.05,
        rh=None,
        rl=None,
        rh_touches=0,
        rl_touches=0,
        features=feats,
        planned_entry=entry_price,
        planned_stop=planned_stop,
        planned_target=None,
        param_version_id=1,
        veto_status="allowed",
        veto_reason=None,
        risk_allowed=True,
        risk_reason="ok",
        size_qty=qty,
        size_notional=qty * entry_price,
        size_margin=qty * entry_price,
        size_risk_amount=qty * stop_dist,
        leverage=1,
        final_action="entered",
        skip_reason=None,
        arm_id=f"{setup}@1h",
        session_tag="open",
        source="arm",
    )
    did = led.record_decision(ev)
    led.record_trade_entry(
        TradeEntry(
            trade_id=trade_id,
            decision_id=did,
            entry_ts=bar_ts + timedelta(minutes=1),
            entry_price=entry_price,
            qty=qty,
            leverage=1,
            fee_entry=0.0,
        )
    )
    led.record_trade_exit(
        TradeExit(
            trade_id=trade_id,
            exit_ts=exit_ts,
            exit_price=exit_price,
            exit_reason="target" if r_target > 0 else ("stop" if r_target < 0 else "manual"),
            planned_exit=exit_price,
            fee_exit=0.0,
            funding_paid=0.0,
        )
    )
    return did


def _build_synthetic_ledger(db_path: Path) -> Path:
    t0 = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)
    clock = _FixedClock(t0)
    led = open_ledger(db_path, "learner", clock=clock)
    try:
        led.init_params(PARAMS, reason="faz5_test_init")
        tid = 1

        # 1) C16: Guclu Aday (36 islem, 4 piyasa, F23 uyumlu > karsit, BIST kur duzeltmeli)
        c16_r = [
            1.8, 1.4, -0.7, 2.1, 1.2, -0.5, 1.9, 1.5, -0.8, 2.3,
            1.6, 1.1, -0.6, 2.0, 1.3, -0.4, 1.7, 1.8, -0.7, 2.2,
            1.5, 1.2, -0.5, 1.9, 1.4, -0.6, 2.0, 1.6, -0.7, 1.8,
            1.3, 1.5, -0.5, 2.1, 1.4, 1.7,
        ]
        market_cycle = [
            ("BTCUSDT", {"market": "crypto", "instrument_id": "BINANCE:BTCUSDT", "quote_currency": "USDT"}),
            ("AAPL", {"market": "us", "instrument_id": "NASDAQ:AAPL", "quote_currency": "USD"}),
            ("THYAO.IS", {
                "market": "bist",
                "instrument_id": "BIST:THYAO",
                "quote_currency": "TRY",
                "entry_usdtry": 35.0,
                "exit_usdtry": 38.5,  # %10 TRY deger kaybi
            }),
            ("XAUUSD", {"market": "commodity", "instrument_id": "OANDA:XAUUSD", "quote_currency": "USD"}),
        ]
        for idx, r_val in enumerate(c16_r):
            day_ts = t0 + timedelta(days=idx, hours=8)
            pair, base_ft = market_cycle[idx % 4]
            ft = dict(base_ft)
            ft["f23"] = 0.65 if r_val > 0 else -0.45
            clock.t = day_ts + timedelta(hours=4)
            _record_closed_trade(
                led,
                trade_id=tid,
                setup="C16",
                pair=pair,
                bar_ts=day_ts,
                exit_ts=day_ts + timedelta(hours=3),
                r_target=r_val,
                features=ft,
            )
            tid += 1

        # 2) C09: C16 ile ayni gunlerde yuksek korelasyonlu (r > 0.95) Aday
        for idx, r_val in enumerate(c16_r):
            day_ts = t0 + timedelta(days=idx, hours=9)
            corr_r = round(r_val * 0.9 + (0.05 if idx % 2 == 0 else -0.03), 4)
            clock.t = day_ts + timedelta(hours=4)
            _record_closed_trade(
                led,
                trade_id=tid,
                setup="C09",
                pair="ETHUSDT",
                bar_ts=day_ts,
                exit_ts=day_ts + timedelta(hours=3),
                r_target=corr_r,
                features={"market": "crypto", "instrument_id": "BINANCE:ETHUSDT", "f23": 0.4},
            )
            tid += 1

        # 3) C10: Tek sansli isleme dayali Zayif strateji (n=32, 31 adet -0.5R, 1 adet +25.0R)
        c10_r = [-0.5] * 31 + [25.0]
        for idx, r_val in enumerate(c10_r):
            day_ts = t0 + timedelta(days=idx, hours=10)
            clock.t = day_ts + timedelta(hours=4)
            _record_closed_trade(
                led,
                trade_id=tid,
                setup="C10",
                pair="SOLUSDT",
                bar_ts=day_ts,
                exit_ts=day_ts + timedelta(hours=2),
                r_target=r_val,
                features={"market": "crypto"},
            )
            tid += 1

        # 4) C15: Pozitif ama istatistiksel olarak anlamsiz -> Izlemede (n=32, yuksek varyans, kucuk pozitif ort.)
        c15_r = [1.2, -1.0] * 16  # ort = +0.10, sd ~ 1.12 -> p > 0.5, ci95_low < 0
        for idx, r_val in enumerate(c15_r):
            day_ts = t0 + timedelta(days=idx, hours=11)
            clock.t = day_ts + timedelta(hours=4)
            _record_closed_trade(
                led,
                trade_id=tid,
                setup="C15",
                pair="MSFT",
                bar_ts=day_ts,
                exit_ts=day_ts + timedelta(hours=2),
                r_target=r_val,
                features={"market": "us", "instrument_id": "NASDAQ:MSFT"},
            )
            tid += 1

        # 5) C11: Sifir kayip + basabas (r==0) + yetersiz orneklem (n=6 < 30)
        c11_r = [1.5, 0.0, 2.0, 0.0, 1.0, 0.5]
        for idx, r_val in enumerate(c11_r):
            day_ts = t0 + timedelta(days=idx, hours=12)
            clock.t = day_ts + timedelta(hours=4)
            _record_closed_trade(
                led,
                trade_id=tid,
                setup="C11",
                pair="ASELS.IS",
                bar_ts=day_ts,
                exit_ts=day_ts + timedelta(hours=2),
                r_target=r_val,
                features={
                    "market": "bist",
                    "instrument_id": "BIST:ASELS",
                    "quote_currency": "TRY",
                    "entry_usdtry": 35.0,
                    "exit_usdtry": 35.0,
                },
            )
            tid += 1
    finally:
        led.close()
    return db_path


# ---------------------------------------------------------------------------
# Birim testleri: istatistik ve finansal metrikler
# ---------------------------------------------------------------------------


def test_ttest_two_sided_matches_student_t_table():
    # df=10 icin kritik t_0.05 = 2.228139 (n=11)
    # Ortalama=2.228139/sqrt(11), std=1 olan sentetik orneklem:
    # Daha basit: iki degerin olceklenmesiyle tam t istatistigi elde edilir.
    df = 10
    n = df + 1
    # Sifir ortalamali simetrik dizi -> var = 1.0 olacak sekilde olcekle
    base = [i - (n - 1) / 2.0 for i in range(n)]
    sd = math.sqrt(sum(x * x for x in base) / df)
    unit = [x / sd for x in base]
    t_crit = 2.2281388519649385
    shift = t_crit / math.sqrt(n)
    sample = [x + shift for x in unit]

    t_stat, p_val = R.one_sample_ttest_two_sided(sample)
    assert t_stat == pytest.approx(t_crit, rel=1e-6)
    assert p_val == pytest.approx(0.05, abs=1e-5)

    # Kenar durumlari: n < 2, sifir varyans
    assert R.one_sample_ttest_two_sided([]) == (None, None)
    assert R.one_sample_ttest_two_sided([1.0]) == (None, None)
    assert R.one_sample_ttest_two_sided([0.0, 0.0, 0.0]) == (0.0, 1.0)
    assert R.one_sample_ttest_two_sided([1.5, 1.5, 1.5]) == (None, 0.0)


def test_benjamini_hochberg_fdr_q_values():
    pvals = {"S1": 0.001, "S2": 0.02, "S3": 0.03, "S4": 0.50, "S5": None}
    qvals = R.benjamini_hochberg_q(pvals)
    # m = 4 gecerli test:
    # S1: 0.001 * 4 / 1 = 0.004
    # S2: 0.02 * 4 / 2 = 0.04
    # S3: 0.03 * 4 / 3 = 0.04
    # S4: 0.50 * 4 / 4 = 0.50
    assert qvals["S1"] == pytest.approx(0.004)
    assert qvals["S2"] == pytest.approx(0.04)
    assert qvals["S3"] == pytest.approx(0.04)
    assert qvals["S4"] == pytest.approx(0.50)
    assert qvals["S5"] is None

    # Monotonluk kontrolu (q[i] <= q[i+1])
    pvals_mono = {"A": 0.01, "B": 0.04, "C": 0.045}
    q_mono = R.benjamini_hochberg_q(pvals_mono)
    # raw: A=0.03, B=0.06, C=0.045 -> sagdan sola min: B=0.045, C=0.045
    assert q_mono["A"] == pytest.approx(0.03)
    assert q_mono["B"] == pytest.approx(0.045)
    assert q_mono["C"] == pytest.approx(0.045)


def test_bootstrap_ci95_deterministic_and_bounds():
    vals = [1.0, 1.5, 0.5, 2.0, -0.5, 1.2, 0.8, 1.7, 0.9, 1.1]
    lo1, hi1 = R.bootstrap_mean_ci95(vals, iters=500, seed=42, salt="C16")
    lo2, hi2 = R.bootstrap_mean_ci95(vals, iters=500, seed=42, salt="C16")
    assert (lo1, hi1) == (lo2, hi2)
    mean = sum(vals) / len(vals)
    assert lo1 is not None and hi1 is not None
    assert lo1 < mean < hi1
    assert R.bootstrap_mean_ci95([1.0], iters=500, seed=42) == (None, None)


def test_trimmed_net_r_and_max_drawdown():
    vals = [-1.0, -1.0, -1.0, -1.0, 20.0]
    assert R.trimmed_net_r(vals, 0.01) == pytest.approx(-4.0)
    assert R.trimmed_net_r(vals, 0.05) == pytest.approx(-4.0)
    assert R.trimmed_net_r([1.0], 0.01) is None
    assert R.trimmed_net_r([], 0.05) is None

    # 100 islemde %1 -> en yuksek 1, %5 -> en yuksek 5 islem atilir
    hundred = [1.0] * 95 + [10.0] * 5
    assert R.trimmed_net_r(hundred, 0.01) == pytest.approx(95.0 + 40.0)
    assert R.trimmed_net_r(hundred, 0.05) == pytest.approx(95.0)

    # Max DD: [2, -1, -2, 1, -0.5] -> eq: 2, 1, -1, 0, -0.5 -> peak=2, min=-1 => mdd=3.0
    assert R.max_drawdown_r([2.0, -1.0, -2.0, 1.0, -0.5]) == pytest.approx(3.0)
    assert R.max_drawdown_r([1.0, 2.0, 0.5]) == pytest.approx(0.0)


def test_bist_real_fx_adjusted_usd_r():
    # +10% TRY kazanci (+2R), ayni donemde USDTRY %10 yukselirse (35 -> 38.5) reel USD-R = 0.0!
    trade = {
        "market": "bist",
        "side": "long",
        "entry_price": 100.0,
        "exit_price": 110.0,
        "planned_entry": 100.0,
        "planned_stop": 95.0,
        "qty": 10.0,
        "planned_risk": 50.0,
        "fee_entry": 0.0,
        "fee_exit": 0.0,
        "funding_paid": 0.0,
        "features": {"entry_usdtry": 35.0, "exit_usdtry": 38.5},
    }
    usd_r, src = R.compute_bist_usd_r(trade)
    assert src == "fx_entry_exit"
    assert usd_r == pytest.approx(0.0, abs=1e-9)

    # Kur sabit kalirsa (35 -> 35) USD-R == TRY-R (+2.0)
    trade["features"] = {"entry_usdtry": 35.0, "exit_usdtry": 35.0}
    usd_r_same, _ = R.compute_bist_usd_r(trade)
    assert usd_r_same == pytest.approx(2.0, abs=1e-9)


# ---------------------------------------------------------------------------
# Entegrasyon testleri: gercek Ledger + salt-okunur + CLI
# ---------------------------------------------------------------------------


def test_full_report_metrics_and_classifications(tmp_path):
    db_path = _build_synthetic_ledger(tmp_path / "ledger.sqlite")

    report = R.build_selection_report(
        ledger_path=db_path,
        strategies_path=STRATEGIES_JSON,
        min_trades=30,
        bootstrap_iters=400,
        seed=42,
    )

    assert report["summary"]["strategy_count"] == 32
    assert report["summary"]["total_closed_trades"] == 36 + 36 + 32 + 32 + 6
    assert report["summary"]["sample_ready_count"] == 4

    by_id = {s["strategy_id"]: s for s in report["strategies"]}
    assert len(by_id) == 32

    # C16 -> Aday
    c16 = by_id["C16"]
    assert c16["n"] == 36
    assert c16["sample_ready"] is True
    assert c16["verdict"] == R.VERDICT_CANDIDATE
    assert c16["total_r"] > 30.0
    assert c16["trim_1pct_r"] is not None and c16["trim_1pct_r"] > 0.0
    assert c16["trim_5pct_r"] is not None and c16["trim_5pct_r"] > 0.0
    assert c16["ci95_low"] is not None and c16["ci95_low"] > 0.0
    assert c16["q_value"] is not None and c16["q_value"] < 0.05
    assert c16["max_dd_r"] > 0.0
    assert c16["mar"] == pytest.approx(c16["total_r"] / abs(c16["max_dd_r"]), abs=1e-2)

    # Piyasa kirilimi (4 piyasa esit 9'ar islem)
    for mkt in ("crypto", "us", "bist", "commodity"):
        assert c16["markets"][mkt]["n"] == 9
        assert c16["markets"][mkt]["avg_r"] is not None

    # F23 rejim kirilimi
    assert c16["f23_regime"]["aligned"]["n"] > 0
    assert c16["f23_regime"]["counter"]["n"] > 0
    assert c16["f23_regime"]["aligned"]["avg_r"] > c16["f23_regime"]["counter"]["avg_r"]

    # BIST reel kur-duzeltmeli USD-R (kur %10 arttigi icin USD-R < TRY-R)
    assert c16["bist_usd_r"]["bist_n"] == 9
    assert c16["bist_usd_r"]["fx_entry_exit_n"] == 9
    assert c16["bist_usd_r"]["total_usd_r"] < c16["bist_usd_r"]["total_try_r_matched"]

    # C10 -> tek sansli islem ayiklaninca Zayif
    c10 = by_id["C10"]
    assert c10["sample_ready"] is True
    assert c10["total_r"] > 0.0
    assert c10["trim_1pct_r"] < 0.0
    assert c10["trim_5pct_r"] < 0.0
    assert c10["verdict"] == R.VERDICT_WEAK

    # C15 -> Izlemede
    c15 = by_id["C15"]
    assert c15["sample_ready"] is True
    assert c15["total_r"] > 0.0
    assert c15["verdict"] == R.VERDICT_WATCH

    # C11 -> sifir kayip (profit_factor=None), basabas ayri, Yetersiz Orneklem
    c11 = by_id["C11"]
    assert c11["n"] == 6
    assert c11["wins"] == 4
    assert c11["losses"] == 0
    assert c11["breakevens"] == 2
    assert c11["profit_factor"] is None
    assert c11["max_dd_r"] == 0.0
    assert c11["mar"] is None
    assert c11["sample_ready"] is False
    assert c11["verdict"] == R.VERDICT_INSUFFICIENT

    # Bos strateji kenar durumu (orn. S05A)
    s05a = by_id["S05A"]
    assert s05a["n"] == 0
    assert s05a["sample_ready"] is False
    assert s05a["avg_r"] is None
    assert s05a["win_rate"] is None
    assert s05a["profit_factor"] is None
    assert s05a["p_value"] is None
    assert s05a["q_value"] is None
    assert s05a["verdict"] == R.VERDICT_INSUFFICIENT

    # Korelasyon matrisi ve yuksek korelasyonlu (C16, C09) cifti uyarisi
    corr_mat = report["correlations"]["matrix"]
    assert corr_mat["C16"]["C09"] is not None and corr_mat["C16"]["C09"] >= 0.95
    high_pairs = report["correlations"]["high_correlation_pairs"]
    assert any(
        {p["strategy_a"], p["strategy_b"]} == {"C16", "C09"} and p["correlation"] >= 0.70
        for p in high_pairs
    )


def test_readonly_mode_and_cli_outputs(tmp_path):
    db_path = _build_synthetic_ledger(tmp_path / "ledger_ro.sqlite")
    # Dosyayi salt-okunur yap ve degismedigini dogrula
    os.chmod(db_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    before_bytes = db_path.read_bytes()

    # open_readonly_sqlite yazmaya izin vermemeli
    con = R.open_readonly_sqlite(db_path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("CREATE TABLE should_fail (x INTEGER)")
    finally:
        con.close()

    market_status_path = tmp_path / "multi_market_status.json"
    market_status_path.write_text(
        json.dumps(
            {
                "updated_at_utc": "2026-12-18T16:00:00Z",
                "usdtry_rate": 36.25,
                "markets": {"bist": {"status": "ok", "note": "Taze 1D veri"}},
            }
        ),
        encoding="utf-8",
    )

    out_md = tmp_path / "out" / "faz5_report.md"
    out_json = tmp_path / "out" / "faz5_report.json"

    rc = R.main(
        [
            "--ledger",
            str(db_path),
            "--strategies",
            str(STRATEGIES_JSON),
            "--market-status",
            str(market_status_path),
            "--out-md",
            str(out_md),
            "--out-json",
            str(out_json),
            "--min-trades",
            "30",
            "--bootstrap-iters",
            "300",
            "--seed",
            "42",
        ]
    )
    assert rc == 0
    assert db_path.read_bytes() == before_bytes

    assert out_md.is_file()
    assert out_json.is_file()
    md_text = out_md.read_text(encoding="utf-8")
    parsed = json.loads(out_json.read_text(encoding="utf-8"))

    assert parsed["summary"]["strategy_count"] == 32
    assert parsed["market_status"]["usdtry_rate"] == pytest.approx(36.25)
    assert "## Yönetici Özeti" in md_text
    assert "## Yüksek Korelasyonlu Strateji Çiftleri" in md_text
    assert "**Aday**" in md_text
    assert "**Zayıf**" in md_text
    assert "**İzlemede**" in md_text
    assert "**Yetersiz Örneklem**" in md_text
    assert "`C16`" in md_text and "`C09`" in md_text

    # Temizlik icin dosya iznini geri ver
    os.chmod(db_path, stat.S_IRUSR | stat.S_IWUSR)
