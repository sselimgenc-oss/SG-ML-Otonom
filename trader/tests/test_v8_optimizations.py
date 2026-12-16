"""v8 optimizasyon testleri: piyasa bazli maliyet, simetrik drift, Telegram HTML kacisi."""
from __future__ import annotations

import pathlib

from faz_h_paper_runner import check_entry_rules, get_market_cost_profile


def test_market_cost_profiles_realistic_ordering():
    bist_p, bist_bps = get_market_cost_profile("bist")
    crypto_p, crypto_bps = get_market_cost_profile("crypto")
    comm_p, comm_bps = get_market_cost_profile("commodity")
    us_p, us_bps = get_market_cost_profile("us_equity")
    assert bist_bps > crypto_bps > comm_bps > us_bps
    assert bist_p.fee_bps_per_side >= 15.0
    assert bist_p.stop_slip_bps >= 15.0
    assert crypto_p.stop_slip_bps >= 10.0


def test_late_entry_drift_is_symmetric():
    r_up = check_entry_rules(
        direction="long", entry_price=100.0, initial_stop=96.0, entry_atr=2.0,
        delayed_price=100.65, path_low=99.8, path_high=100.7,
        min_risk_atr=0.5, late_entry_max_drift_atr=0.25,
    )
    assert not r_up["ok"] and r_up["status"] == "late_entry_rejected"
    r_dn = check_entry_rules(
        direction="long", entry_price=100.0, initial_stop=96.0, entry_atr=2.0,
        delayed_price=99.35, path_low=99.3, path_high=100.1,
        min_risk_atr=0.5, late_entry_max_drift_atr=0.25,
    )
    assert not r_dn["ok"] and r_dn["status"] == "late_entry_rejected"
    r_ok = check_entry_rules(
        direction="long", entry_price=100.0, initial_stop=96.0, entry_atr=2.0,
        delayed_price=99.80, path_low=99.7, path_high=100.1,
        min_risk_atr=0.5, late_entry_max_drift_atr=0.25,
    )
    assert r_ok["ok"] and r_ok["status"] == "accepted"


def test_telegram_bot_uses_html_escape_and_stays_readonly():
    bot_src = (pathlib.Path(__file__).resolve().parents[1] / "src/trader_telegram/bot.py").read_text(encoding="utf-8")
    assert "import html" in bot_src
    assert "html.escape(sid)" in bot_src
    assert "html.escape(tier_label)" in bot_src
    assert "trader_engine" not in bot_src
