#!/usr/bin/env python3
"""SG-ML-Otonom — ABD 30, BIST 30 ve Emtia 9 Günlük (1D) Anahtarsız Güncelleyici ve 5 Ana Strateji Tarayıcısı.

- Sıfır piyasa API anahtarı (Yahoo Finance public chart, yalnız kapanmış 1D mumlar).
- Kapanmış 1D barlarından haftalık (1W) HTF barlarını üretir ve son kapanmış günlük barda
  5 Ana Stratejiyi (C10, C14, C16, C20, C08) tarar.
- Yeni sinyalleri group_id dedup ile notifications_main.jsonl dosyasına ekler (Telegram Kontrol Merkezi gönderir).
- Canlı/testnet emir kilidi (LiveExecutionDisabledError) ve araştırma holdout deposu (faz_d_bars.sqlite) koruması aktiftir.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

_HERE = Path(__file__).resolve().parent
_REPO_TRADER = _HERE.parent
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import crypto29_auto_scanner as SCANNER  # noqa: E402
import crypto29_paper_bridge as BRIDGE  # noqa: E402
from trader_engine.errors import LiveExecutionDisabledError  # noqa: E402
from trader_engine.execution_guard import (  # noqa: E402
    assert_no_live_env_override,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.instruments import (  # noqa: E402
    AssetClass,
    InstrumentMetadata,
    InstrumentType,
    load_universe_config,
)
from trader_engine.marketdata.adapter import MarketBar  # noqa: E402
from trader_engine.swing import (  # noqa: E402
    CANDIDATE_IDS,
    NotificationStage,
    build_r21_timestamps,
    compute_r21_features,
    format_dry_run_telegram,
    group_multi_strategy_signals,
    load_paper_strategy_contract,
    scan_candidate_signals,
)
from trader_engine.swing.indicators import EPS, is_finite_num  # noqa: E402

UTC = timezone.utc
DEFAULT_LEARNER_DIR = _REPO_TRADER / "var" / "learner"
DEFAULT_STATUS_OUT = DEFAULT_LEARNER_DIR / "multi_market_status.json"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

CANDIDATE_SHORT_TO_FULL = {cid.split("_", 1)[0]: cid for cid in CANDIDATE_IDS}
CANDIDATE_FULL_TO_SHORT = {cid: cid.split("_", 1)[0] for cid in CANDIDATE_IDS}

COMMODITY_YAHOO_MAP: dict[str, tuple[str, float]] = {
    "GLOBAL:XAUUSD:SPOT": ("GC=F", 1.0),
    "GLOBAL:XAGUSD:SPOT": ("SI=F", 1.0),
    "GLOBAL:UKOIL:SPOT": ("BZ=F", 1.0),
    "GLOBAL:NATURALGAS:SPOT": ("NG=F", 1.0),
    "GLOBAL:PALLADIUM:SPOT": ("PA=F", 1.0),
    "GLOBAL:PLATINUM:SPOT": ("PL=F", 1.0),
    "GLOBAL:WHEAT:SPOT": ("ZW=F", 0.01),
    "GLOBAL:COFFEE:SPOT": ("KC=F", 0.01),
    "GLOBAL:COPPER:SPOT": ("HG=F", 1.0),
}


def resolve_yahoo_symbol(inst: InstrumentMetadata) -> tuple[str, float]:
    if inst.instrument_type == InstrumentType.US_EQUITY:
        return inst.symbol.replace(".", "-"), 1.0
    if inst.instrument_type == InstrumentType.BIST_EQUITY:
        return f"{inst.symbol}.IS", 1.0
    if inst.instrument_type == InstrumentType.COMMODITY_SPOT:
        if inst.instrument_id not in COMMODITY_YAHOO_MAP:
            raise KeyError(f"Yahoo emtia eşlemesi yok: {inst.instrument_id}")
        return COMMODITY_YAHOO_MAP[inst.instrument_id]
    raise ValueError(f"Desteklenmeyen enstrüman türü: {inst.instrument_type}")


def _default_http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: tuple[int, int] = (5, 12),
) -> tuple[int, Any]:
    try:
        r = requests.get(
            url,
            params=params,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (SG-ML-Otonom/Keyless-Paper)"},
        )
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body
    except requests.RequestException as exc:
        return 0, {"error": type(exc).__name__}


def _finite(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def fetch_yahoo_closed_1d(
    inst: InstrumentMetadata,
    *,
    now_utc: datetime,
    lookback_days: int = 450,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[MarketBar]:
    """API anahtarsız Yahoo Finance public chart ucundan yalnızca kapanmış 1D barları çeker."""
    ysym, scale = resolve_yahoo_symbol(inst)
    period2 = int(now_utc.timestamp())
    period1 = int((now_utc - timedelta(days=lookback_days)).timestamp())
    url = YAHOO_CHART_URL.format(symbol=quote(ysym, safe=""))
    status, body = http_get(
        url,
        params={"interval": "1d", "period1": period1, "period2": period2, "includePrePost": "false"},
    )
    if status != 200 or not isinstance(body, Mapping):
        return []
    chart = body.get("chart")
    results = (chart.get("result") or []) if isinstance(chart, Mapping) else []
    if not results or not isinstance(results[0], Mapping):
        return []

    r0 = results[0]
    timestamps = r0.get("timestamp") or []
    ind = r0.get("indicators") or {}
    quotes = (ind.get("quote") or []) if isinstance(ind, Mapping) else []
    if not quotes or not isinstance(quotes[0], Mapping):
        return []
    q0 = quotes[0]
    opens = q0.get("open") or []
    highs = q0.get("high") or []
    lows = q0.get("low") or []
    closes = q0.get("close") or []
    vols = q0.get("volume") or []

    bars: list[MarketBar] = []
    for i, ts_raw in enumerate(timestamps):
        if i >= len(opens) or i >= len(highs) or i >= len(lows) or i >= len(closes):
            continue
        o, h, l, c = _finite(opens[i]), _finite(highs[i]), _finite(lows[i]), _finite(closes[i])
        if o is None or h is None or l is None or c is None or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        v = _finite(vols[i]) if i < len(vols) else 0.0
        ots = datetime.fromtimestamp(int(ts_raw), tz=UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        cts = ots + timedelta(days=1)
        if cts > now_utc:
            continue
        bars.append(
            MarketBar(
                instrument_id=inst.instrument_id,
                provider="yahoo_finance",
                timeframe="1d",
                open_ts=ots,
                close_ts=cts,
                available_ts=cts,
                open=o * scale,
                high=h * scale,
                low=l * scale,
                close=c * scale,
                volume=max(0.0, v or 0.0),
                currency=inst.quote_currency.value,
                adjustment_type="raw",
                is_complete=True,
                quality_flags=("keyless_yahoo_1d",),
            )
        )
    return bars


def aggregate_1d_to_1w(daily_bars: Sequence[MarketBar], *, now_utc: datetime) -> list[MarketBar]:
    """Kapanmış 1D barlarından haftalık (1W) HTF barları üretir."""
    buckets: dict[datetime, list[MarketBar]] = {}
    for b in daily_bars:
        ots = b.open_ts.astimezone(UTC)
        ws = (ots - timedelta(days=ots.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        buckets.setdefault(ws, []).append(b)

    out: list[MarketBar] = []
    for ws in sorted(buckets):
        we = ws + timedelta(days=7)
        if we > now_utc:
            continue  # henüz kapanmamış hafta
        chunk = sorted(buckets[ws], key=lambda x: x.open_ts)
        if not chunk:
            continue
        b0 = chunk[0]
        out.append(
            MarketBar(
                instrument_id=b0.instrument_id,
                provider=b0.provider,
                timeframe="1w",
                open_ts=ws,
                close_ts=we,
                available_ts=we,
                open=b0.open,
                high=max(x.high for x in chunk),
                low=min(x.low for x in chunk),
                close=chunk[-1].close,
                volume=sum(x.volume for x in chunk),
                currency=b0.currency,
                adjustment_type=b0.adjustment_type,
                is_complete=True,
                quality_flags=("aggregated_from_1d",),
            )
        )
    return out


def _scan_latest_daily_main5(
    *,
    inst: InstrumentMetadata,
    market: str,
    bars_1d: Sequence[MarketBar],
    bars_1w: Sequence[MarketBar],
    contract: Mapping[str, Any],
    model_dict: Mapping[str, Any] | None,
    now_utc: datetime,
) -> dict[str, Any] | None:
    """Son kapanmış 1D barında yalnızca 5 Ana Strateji (C10, C14, C16, C20, C08) sinyali üretir."""
    if len(bars_1d) < 205 or len(bars_1w) < 52:
        return None

    min_risk_atr = float(contract["rules"].get("min_risk_atr", 0.25))
    main_short_list: list[str] = list(contract["tiers"]["main"]["strategies"])
    main_full_ids = {CANDIDATE_SHORT_TO_FULL[s] for s in main_short_list if s in CANDIDATE_SHORT_TO_FULL}
    exit_policies = contract["exit_policies"]

    all_sigs = scan_candidate_signals(
        bars_1d,
        bars_1w,
        instrument_id=inst.instrument_id,
        timeframe="1d",
    )
    latest_idx = len(bars_1d) - 1
    valid_sigs: list[dict[str, Any]] = []
    for s in all_sigs:
        if int(s.get("bar_index", -1)) != latest_idx or str(s.get("strategy_id", "")) not in main_full_ids:
            continue
        entry_px = float(s["entry_price"])
        stop_px = float(s["initial_stop"])
        atr_val = float(s["entry_atr"])
        if not (is_finite_num(entry_px) and is_finite_num(stop_px) and is_finite_num(atr_val)) or atr_val <= 0:
            continue
        stop_dist = (entry_px - stop_px) if s["direction"] == "long" else (stop_px - entry_px)
        if stop_dist <= 0 or (stop_dist / max(atr_val, EPS)) < min_risk_atr:
            continue
        short_sid = CANDIDATE_FULL_TO_SHORT.get(str(s["strategy_id"]), str(s["strategy_id"]))
        valid_sigs.append({**s, "short_strategy_id": short_sid})

    if not valid_sigs:
        return None

    winner = valid_sigs[0]
    dts: datetime = winner["decision_ts"]
    grp = group_multi_strategy_signals(valid_sigs)[0]
    exit_pol = exit_policies[winner["short_strategy_id"]][market]

    fv = compute_r21_features(
        signal_id=winner["signal_id"],
        instrument_id=inst.instrument_id,
        timeframe="1d",
        direction=winner["direction"],
        decision_ts=dts,
        opens=[b.open for b in bars_1d],
        highs=[b.high for b in bars_1d],
        lows=[b.low for b in bars_1d],
        closes=[b.close for b in bars_1d],
        volumes=[b.volume for b in bars_1d],
        htf_closes=[b.close for b in bars_1w if b.close_ts <= dts],
        htf_highs=[b.high for b in bars_1w if b.close_ts <= dts],
        htf_lows=[b.low for b in bars_1w if b.close_ts <= dts],
        initial_stop=float(winner["initial_stop"]),
        estimated_cost_bps=24.0,
    )
    ml1_skor = BRIDGE._score_ml1_optional(fv, model_dict)
    ts_r21 = build_r21_timestamps(bar_close_ts=dts, timeframe="1d", notification_sent_ts=now_utc)
    stop_dist_w = abs(float(winner["entry_price"]) - float(winner["initial_stop"]))
    dry_payload = format_dry_run_telegram(
        stage=NotificationStage.ENTRY_READY,
        instrument_id=inst.instrument_id,
        strategy_id=",".join(grp.strategy_ids),
        strategy_version="2.1.0",
        timeframe="1d",
        direction=winner["direction"],
        signal_close=float(winner["entry_price"]),
        initial_stop=float(winner["initial_stop"]),
        entry_zone=(
            float(winner["entry_price"]) - 0.15 * stop_dist_w,
            float(winner["entry_price"]) + 0.25 * stop_dist_w,
        ),
        exit_policy=exit_pol,
        timestamps=ts_r21,
        reason=f"merged_{len(valid_sigs)}_signals:{grp.relation}",
        group_id=grp.group_id,
    )
    return {
        "schema": "main_notification/1",
        "group_id": grp.group_id,
        "instrument_id": inst.instrument_id,
        "market": market,
        "decision_ts": BRIDGE._fmt_iso(dts),
        "relation": grp.relation,
        "strategy_ids": list(grp.strategy_ids),
        "short_strategy_ids": [CANDIDATE_FULL_TO_SHORT.get(x, x) for x in grp.strategy_ids],
        "signal_ids": list(grp.signal_ids),
        "selected_signal_id": winner["signal_id"],
        "selected_strategy_id": winner["short_strategy_id"],
        "merged_count": len(valid_sigs),
        "ml1_skor": round(ml1_skor, 6) if (ml1_skor is not None and math.isfinite(ml1_skor)) else None,
        "payload": dry_payload,
    }


def run_multi_market_update(
    *,
    universe_path: Path = SCANNER.DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = SCANNER.DEFAULT_PAPER_BARS_DB,
    learner_dir: Path = DEFAULT_LEARNER_DIR,
    status_out_path: Path | None = None,
    now_override: datetime | None = None,
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> dict[str, Any]:
    """ABD 30, BIST 30 ve Emtia 9'u günceller, 5 Ana Stratejiyle tarar ve yeni sinyalleri notifications_main.jsonl'a ekler."""
    assert_no_live_env_override(os.environ, context="multi_market_paper_updater")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"multi_market_paper_updater mode={mode!r}")
    assert_supported_mode(mode, context="multi_market_paper_updater")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    if bars_db_path.name == "faz_d_bars.sqlite":
        raise ValueError("GÜVENLİK: Canlı paper güncelleyici faz_d_bars.sqlite araştırma deposuna yazamaz.")

    now_utc = (now_override or datetime.now(UTC)).astimezone(UTC)
    universe = load_universe_config(universe_path, allow_fixture=False)

    groups: dict[str, list[InstrumentMetadata]] = {
        "us": [
            i for i in universe.instruments
            if i.active and i.asset_class == AssetClass.EQUITY and i.instrument_type == InstrumentType.US_EQUITY
        ],
        "bist": [
            i for i in universe.instruments
            if i.active and i.instrument_type == InstrumentType.BIST_EQUITY
        ],
        "commodity": [
            i for i in universe.instruments
            if i.active and i.asset_class == AssetClass.COMMODITY
        ],
    }

    model_dict: dict[str, Any] | None = None
    model_path = learner_dir / "ml1_ogren" / "model_32.json"
    if model_path.is_file():
        try:
            loaded = json.loads(model_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("trained"):
                model_dict = loaded
        except (OSError, ValueError):
            model_dict = None

    con = SCANNER._init_paper_bars_db(bars_db_path)
    markets_report: dict[str, Any] = {}
    new_notifications: list[dict[str, Any]] = []
    try:
        for mkt, insts in groups.items():
            upd, total_bars, sig_cnt = 0, 0, 0
            for inst in insts:
                bars_1d = fetch_yahoo_closed_1d(inst, now_utc=now_utc, http_get=http_get)
                w, _ = SCANNER._upsert_closed_bars(con, bars_1d, now_utc)
                if w > 0:
                    upd += 1
                    total_bars += w
                bars_1w = aggregate_1d_to_1w(bars_1d, now_utc=now_utc)
                if bars_1w:
                    SCANNER._upsert_closed_bars(con, bars_1w, now_utc)
                notif = _scan_latest_daily_main5(
                    inst=inst,
                    market=mkt,
                    bars_1d=bars_1d,
                    bars_1w=bars_1w,
                    contract=contract,
                    model_dict=model_dict,
                    now_utc=now_utc,
                )
                if notif is not None:
                    new_notifications.append(notif)
                    sig_cnt += 1
            markets_report[mkt] = {
                "target": len(insts),
                "updated": upd,
                "bars_written": total_bars,
                "signals_found": sig_cnt,
                "provider": "yahoo_finance_keyless",
                "status": "ok" if upd > 0 else "no_bars",
                "note": f"Anahtarsız 1D: {upd}/{len(insts)} güncellendi · {sig_cnt} yeni Ana sinyal.",
            }
    finally:
        con.close()

    emitted_new = 0
    if new_notifications:
        notif_path = learner_dir / "notifications_main.jsonl"
        notif_path.parent.mkdir(parents=True, exist_ok=True)
        existing_gids = BRIDGE._read_existing_group_ids(notif_path)
        to_append = [n for n in new_notifications if str(n.get("group_id") or "") not in existing_gids]
        if to_append:
            with open(notif_path, "a", encoding="utf-8") as fh:
                for rec in to_append:
                    fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
                fh.flush()
            emitted_new = len(to_append)

    usdtry_rate: float | None = None
    try:
        st_fx, body_fx = http_get(
            YAHOO_CHART_URL.format(symbol=quote("USDTRY=X", safe="")),
            params={"interval": "1d", "range": "5d"},
        )
        if st_fx == 200 and isinstance(body_fx, Mapping):
            res_fx = ((body_fx.get("chart") or {}).get("result") or [])
            if res_fx and isinstance(res_fx[0], Mapping):
                closes_fx = (((res_fx[0].get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
                valid_fx = [v for v in (_finite(x) for x in closes_fx) if v is not None and v > 0]
                if valid_fx:
                    usdtry_rate = round(valid_fx[-1], 4)
    except Exception:  # noqa: BLE001
        usdtry_rate = None

    out_path = status_out_path or (learner_dir / "multi_market_status.json")
    report = {
        "schema": "multi_market_paper_updater/3",
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "live_execution_disabled": True,
        "api_key_required": False,
        "usdtry_rate": usdtry_rate,
        "emitted_new_signals": emitted_new,
        "markets": markets_report,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, out_path)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SG-ML-Otonom ABD 30, BIST 30 ve Emtia 9 Günlük Tarayıcı")
    ap.add_argument("--bars-db", type=Path, default=SCANNER.DEFAULT_PAPER_BARS_DB)
    ap.add_argument("--learner-dir", type=Path, default=DEFAULT_LEARNER_DIR)
    ap.add_argument("--status-out", type=Path, default=None)
    ap.add_argument("--mode", type=str, default="paper")
    args = ap.parse_args(list(argv) if argv is not None else None)

    res = run_multi_market_update(
        bars_db_path=args.bars_db,
        learner_dir=args.learner_dir,
        status_out_path=args.status_out,
        mode=args.mode,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
