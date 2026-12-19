#!/usr/bin/env python3
"""SG-ML-Otonom — ABD 30, BIST 30 ve Emtia 9 Günlük (1D) Anahtarsız Güncelleyici ve 32 Strateji Sanal Takipçisi.

- Sıfır piyasa API anahtarı (Yahoo Finance public chart, yalnız kapanmış 1D mumlar).
- Kapanış zamanı sabit piyasa bazlı UTC saatleriyle değil; sağlayıcı seans üstverisi
  (`meta.currentTradingPeriod.regular`) ve üretim seans takvimi (`config/calendars/*.json`,
  IANA ZoneInfo, DST ve erken kapanış destekli) üzerinden belirlenir.
- Enstrüman bazlı tazelik ve işlenmiş seans kontrolü: beklenen son kapanmış mum hazır ve
  henüz işlenmemişse yeni sinyal taramasına alınır; gecikmiş, eksik, açık veya daha önce
  işlenmiş seanslardan yeni sinyal üretilmez (mevcut açık pozisyonların stop takibi korunur).
- Canlı/testnet emir kilidi (LiveExecutionDisabledError) ve araştırma holdout deposu (faz_d_bars.sqlite) koruması aktiftir.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import json
import math
import os
import sqlite3
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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
import live_paper_tracker as TRACKER  # noqa: E402
import sync_panel_readonly as SYNC  # noqa: E402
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
from trader_engine.market_calendar import (  # noqa: E402
    CalendarMissingError,
    CalendarRegistry,
    MarketCalendarSpec,
    load_production_calendars,
)
from trader_engine.marketdata.adapter import MarketBar  # noqa: E402
from trader_engine.swing import (  # noqa: E402
    CANDIDATE_IDS,
    NotificationStage,
    build_r21_timestamps,
    compute_market_feature_context,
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
DEFAULT_CALENDAR_DIR = _REPO_TRADER / "config" / "calendars"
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


def _safe_zoneinfo(tz_name: str | None) -> ZoneInfo | None:
    if not tz_name or not isinstance(tz_name, str):
        return None
    try:
        return ZoneInfo(tz_name.strip())
    except ZoneInfoNotFoundError:
        return None


def _load_calendar_for_instrument(
    inst: InstrumentMetadata,
    registry: CalendarRegistry | None,
) -> MarketCalendarSpec | None:
    if registry is None:
        return None
    try:
        return registry.get(inst.calendar_id, allow_fixture=False)
    except CalendarMissingError:
        return None


def _extract_provider_regular_period(
    meta: Mapping[str, Any] | None,
    *,
    calendar_spec: MarketCalendarSpec | None = None,
) -> tuple[datetime, datetime] | None:
    if not isinstance(meta, Mapping):
        return None
    ctp = meta.get("currentTradingPeriod")
    if not isinstance(ctp, Mapping):
        return None
    reg = ctp.get("regular")
    if not isinstance(reg, Mapping):
        return None
    s_raw = reg.get("start")
    e_raw = reg.get("end")
    if isinstance(s_raw, bool) or isinstance(e_raw, bool) or s_raw is None or e_raw is None:
        return None
    try:
        s_i = int(s_raw)
        e_i = int(e_raw)
    except (TypeError, ValueError):
        return None
    if e_i <= s_i:
        return None
    # Yahoo Finance emtia vadeli kontratlarinda gercek kapanis yerine ~24 saatlik yapay pencere dondurur; takvim kapanisina dus.
    if calendar_spec is not None and calendar_spec.market_kind == "commodity" and (e_i - s_i) >= 82800:
        return None
    return datetime.fromtimestamp(s_i, tz=UTC), datetime.fromtimestamp(e_i, tz=UTC)


def _calendar_close_utc(cal: MarketCalendarSpec, trade_date: date) -> datetime | None:
    sw = cal.session_for_date(trade_date)
    if sw is None:
        return None
    if sw.closing_auction is not None:
        return sw.closing_auction[1]
    return sw.close_utc


def _resolve_tz(
    inst: InstrumentMetadata,
    meta: Mapping[str, Any] | None,
    cal: MarketCalendarSpec | None,
) -> ZoneInfo:
    if isinstance(meta, Mapping):
        tz = _safe_zoneinfo(meta.get("exchangeTimezoneName"))
        if tz is not None:
            return tz
    if cal is not None:
        return cal.tz()
    tz_inst = _safe_zoneinfo(inst.exchange_timezone)
    if tz_inst is not None:
        return tz_inst
    return ZoneInfo("UTC")


def _effective_provider_close_utc(
    reg_end: datetime,
    trade_date: date,
    cal: MarketCalendarSpec | None,
) -> datetime:
    """Sağlayıcı kapanışını döndürür; BIST normal seansında kapanış müzayedesini dikkate alır."""
    if cal is not None and cal.market_kind == "bist" and cal.closing_auction_end is not None:
        sw = cal.session_for_date(trade_date)
        if sw is not None and sw.closing_auction is not None and reg_end >= sw.close_utc:
            return max(reg_end, sw.closing_auction[1])
    return reg_end


def resolve_daily_bar_session(
    inst: InstrumentMetadata,
    ts_raw: int,
    *,
    meta: Mapping[str, Any] | None = None,
    calendar_spec: MarketCalendarSpec | None = None,
) -> tuple[datetime, datetime, date]:
    """Tek bir 1D mum için (kanonik open_ts UTC, kesin close_ts UTC, yerel trade_date) üretir.

    - Kanonik `open_ts` her zaman `YYYY-MM-DDT00:00:00Z` (yerel işlem günü) olarak tutulur;
      böylece mevcut DB'de `close_ts = T+1 00:00Z` ile kayıtlı aynı seans ikinci satır açmaz.
    - `close_ts` asla sabit piyasa UTC saatlerinden alınmaz: önce sağlayıcının
      `meta.currentTradingPeriod.regular` penceresi, yoksa IANA takvim (`MarketCalendarSpec`) kullanılır.
    """
    tz = _resolve_tz(inst, meta, calendar_spec)
    raw_dt = datetime.fromtimestamp(int(ts_raw), tz=UTC)
    reg_period = _extract_provider_regular_period(meta, calendar_spec=calendar_spec)
    in_reg = reg_period is not None and (reg_period[0] <= raw_dt < reg_period[1])
    if raw_dt.hour == 0 and raw_dt.minute == 0 and raw_dt.second == 0 and not in_reg:
        local_date = raw_dt.date()
    else:
        local_date = raw_dt.astimezone(tz).date()
    open_ts = datetime(local_date.year, local_date.month, local_date.day, 0, 0, tzinfo=UTC)
    if reg_period is not None:
        reg_start, reg_end = reg_period
        reg_date = reg_start.astimezone(tz).date()
        if (reg_start <= raw_dt < reg_end) or (reg_date == local_date):
            close_ts = _effective_provider_close_utc(reg_end, local_date, calendar_spec)
            return open_ts, close_ts, local_date

    if calendar_spec is not None:
        cal_close = _calendar_close_utc(calendar_spec, local_date)
        if cal_close is not None:
            return open_ts, cal_close, local_date

    # Takvimde olmayan/tatil günü için muhafazakâr yerel gün sonu (erken kapanmış kabul edilmez)
    fallback_close = datetime.combine(local_date + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(UTC)
    return open_ts, fallback_close, local_date


def expected_latest_closed_session(
    inst: InstrumentMetadata,
    *,
    now_utc: datetime,
    meta: Mapping[str, Any] | None = None,
    calendar_spec: MarketCalendarSpec | None = None,
) -> tuple[date | None, datetime | None]:
    """`now_utc` anı itibarıyla enstrümandan beklenen son kapanmış işlem gününü ve UTC kapanışını döndürür."""
    now_u = now_utc.astimezone(UTC)
    tz = _resolve_tz(inst, meta, calendar_spec)
    now_local_date = now_u.astimezone(tz).date()

    reg_period = _extract_provider_regular_period(meta, calendar_spec=calendar_spec)
    provider_exp: tuple[date, datetime] | None = None
    start_walk_date = now_local_date
    if reg_period is not None:
        reg_start, reg_end = reg_period
        reg_date = reg_start.astimezone(tz).date()
        reg_close = _effective_provider_close_utc(reg_end, reg_date, calendar_spec)
        if reg_date >= now_local_date:
            if reg_close <= now_u:
                return reg_date, reg_close
            # Bugünün seansı sağlayıcıya göre hâlâ açık -> bir önceki kapanmış seansı bekle
            start_walk_date = reg_date - timedelta(days=1)
        elif reg_close <= now_u:
            # Sağlayıcı üstverisi eski bir güne ait olabilir; takvimle kıyaslanmak üzere sakla
            provider_exp = (reg_date, reg_close)

    cal_exp: tuple[date, datetime] | None = None
    if calendar_spec is not None:
        for delta in range(0, 12):
            d = start_walk_date - timedelta(days=delta)
            c_utc = _calendar_close_utc(calendar_spec, d)
            if c_utc is not None and c_utc <= now_u:
                cal_exp = (d, c_utc)
                break

    if cal_exp is not None and provider_exp is not None:
        return cal_exp if cal_exp[0] >= provider_exp[0] else provider_exp
    if cal_exp is not None:
        return cal_exp
    if provider_exp is not None:
        return provider_exp

    # Takvim yoksa hafta içi en son yerel kapanmış gün
    for delta in range(0, 10):
        d = start_walk_date - timedelta(days=delta)
        if d.weekday() >= 5:
            continue
        c_utc = datetime.combine(d + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(UTC)
        if c_utc <= now_u:
            return d, c_utc
    return None, None


def fetch_yahoo_closed_1d_with_meta(
    inst: InstrumentMetadata,
    *,
    now_utc: datetime,
    lookback_days: int = 450,
    calendar_spec: MarketCalendarSpec | None = None,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> tuple[list[MarketBar], dict[str, Any] | None]:
    """API anahtarsız Yahoo Finance public chart ucundan yalnızca kapanmış 1D barları ve sağlayıcı üstverisini çeker."""
    ysym, scale = resolve_yahoo_symbol(inst)
    period2 = int(now_utc.timestamp())
    period1 = int((now_utc - timedelta(days=lookback_days)).timestamp())
    url = YAHOO_CHART_URL.format(symbol=quote(ysym, safe=""))
    status, body = http_get(
        url,
        params={"interval": "1d", "period1": period1, "period2": period2, "includePrePost": "false"},
    )
    if status != 200 or not isinstance(body, Mapping):
        return [], None
    chart = body.get("chart")
    results = (chart.get("result") or []) if isinstance(chart, Mapping) else []
    if not results or not isinstance(results[0], Mapping):
        return [], None

    r0 = results[0]
    meta = dict(r0.get("meta")) if isinstance(r0.get("meta"), Mapping) else None
    timestamps = r0.get("timestamp") or []
    ind = r0.get("indicators") or {}
    quotes = (ind.get("quote") or []) if isinstance(ind, Mapping) else []
    if not quotes or not isinstance(quotes[0], Mapping):
        return [], meta
    q0 = quotes[0]
    opens = q0.get("open") or []
    highs = q0.get("high") or []
    lows = q0.get("low") or []
    closes = q0.get("close") or []
    vols = q0.get("volume") or []

    now_u = now_utc.astimezone(UTC)
    by_open: dict[datetime, MarketBar] = {}
    for i, ts_raw in enumerate(timestamps):
        if i >= len(opens) or i >= len(highs) or i >= len(lows) or i >= len(closes):
            continue
        o, h, l, c = _finite(opens[i]), _finite(highs[i]), _finite(lows[i]), _finite(closes[i])
        if o is None or h is None or l is None or c is None or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        v = _finite(vols[i]) if i < len(vols) else 0.0
        ots, cts, _ = resolve_daily_bar_session(inst, int(ts_raw), meta=meta, calendar_spec=calendar_spec)
        if cts > now_u:
            continue
        by_open[ots] = MarketBar(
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
    bars = [by_open[k] for k in sorted(by_open)]
    return bars, meta


def fetch_yahoo_closed_1d(
    inst: InstrumentMetadata,
    *,
    now_utc: datetime,
    lookback_days: int = 450,
    calendar_spec: MarketCalendarSpec | None = None,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[MarketBar]:
    """Geriye dönük uyumlu sarmalayıcı: yalnızca kapanmış 1D bar listesini döndürür."""
    cal = calendar_spec
    if cal is None and DEFAULT_CALENDAR_DIR.is_dir():
        try:
            cal = _load_calendar_for_instrument(inst, load_production_calendars(DEFAULT_CALENDAR_DIR))
        except Exception:  # noqa: BLE001
            cal = None
    bars, _ = fetch_yahoo_closed_1d_with_meta(
        inst,
        now_utc=now_utc,
        lookback_days=lookback_days,
        calendar_spec=cal,
        http_get=http_get,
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
    market_bars_by_inst: Mapping[str, Sequence[MarketBar]] | None = None,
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
        allow_holdout=True,
        include_last_bar=True,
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
        stop_dist = (entry_px - stop_px) if str(s.get("direction") or "long") == "long" else (stop_px - entry_px)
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

    mctx = compute_market_feature_context(
        instrument_id=inst.instrument_id,
        direction=winner["direction"],
        decision_ts=dts,
        market=market,
        market_bars_by_inst=market_bars_by_inst or {},
    )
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
        benchmark_closes=mctx.benchmark_closes,
        sector_rs_value=mctx.sector_rs_value,
        universe_rs_percentile=mctx.universe_rs_percentile,
        index_trend_alignment=mctx.index_trend_alignment,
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


def _load_daily_scan_state(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    except (OSError, ValueError):
        pass
    return {"schema": "daily_scan_state/1", "processed_open_ts": {}}


def _save_daily_scan_state(path: Path, state: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(dict(state), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def _daily_state_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _init_legacy_processed_table(con: sqlite3.Connection) -> None:
    with con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_legacy_processed_sessions (
                instrument_id TEXT NOT NULL,
                open_ts TEXT NOT NULL,
                legacy_close_ts TEXT NOT NULL,
                migrated_at_utc TEXT NOT NULL,
                PRIMARY KEY (instrument_id, open_ts)
            )
            """
        )


def _existing_1d_close_ts_map(con: sqlite3.Connection) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    rows = con.execute("SELECT instrument_id, open_ts, close_ts FROM market_bars WHERE timeframe = '1d'").fetchall()
    for iid, ots, cts in rows:
        out[(str(iid), str(ots))] = str(cts)
    return out


def _load_legacy_processed_sessions(con: sqlite3.Connection) -> set[tuple[str, str]]:
    rows = con.execute("SELECT instrument_id, open_ts FROM daily_legacy_processed_sessions").fetchall()
    return {(str(iid), str(ots)) for iid, ots in rows}


def _record_legacy_processed_sessions(
    con: sqlite3.Connection,
    entries: Sequence[tuple[str, str, str]],
    migrated_at_iso: str,
) -> None:
    if not entries:
        return
    with con:
        con.executemany(
            """
            INSERT OR IGNORE INTO daily_legacy_processed_sessions (
                instrument_id, open_ts, legacy_close_ts, migrated_at_utc
            ) VALUES (?, ?, ?, ?)
            """,
            [(iid, ots, lcts, migrated_at_iso) for iid, ots, lcts in entries],
        )


def run_multi_market_update(
    *,
    universe_path: Path = SCANNER.DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = SCANNER.DEFAULT_PAPER_BARS_DB,
    learner_dir: Path = DEFAULT_LEARNER_DIR,
    calendar_dir: Path = DEFAULT_CALENDAR_DIR,
    status_out_path: Path | None = None,
    sync_dest_dir: Path | None = None,
    state_lock_path: Path | None = None,
    now_override: datetime | None = None,
    markets: Sequence[str] = ("us", "bist", "commodity"),
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> dict[str, Any]:
    """ABD 30, BIST 30 ve Emtia 9'u günceller, taze kapanmış enstrümanlarda 32 stratejiyi çalıştırır."""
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
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    universe = load_universe_config(universe_path, allow_fixture=False)
    cal_registry = load_production_calendars(calendar_dir) if calendar_dir.is_dir() else None

    valid_markets = ("us", "bist", "commodity")
    active_markets = tuple(m for m in (str(x).strip().lower() for x in markets) if m in valid_markets)
    if not active_markets:
        raise ValueError(f"Gecersiz piyasa listesi: {markets!r} (beklenen: {valid_markets})")

    all_groups: dict[str, list[InstrumentMetadata]] = {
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
    groups: dict[str, list[InstrumentMetadata]] = {m: all_groups[m] for m in active_markets}

    # Network verisini kilit dışında al; kilit altında eski prefetch sonucunun güncel durumu ezmesini önle.
    prefetched: dict[str, tuple[MarketCalendarSpec | None, list[MarketBar], Mapping[str, Any] | None]] = {}
    for insts in groups.values():
        for inst in insts:
            cal = _load_calendar_for_instrument(inst, cal_registry)
            bars_1d, meta = fetch_yahoo_closed_1d_with_meta(
                inst, now_utc=now_utc, calendar_spec=cal, http_get=http_get,
            )
            prefetched[inst.instrument_id] = (cal, bars_1d, meta)
    usdtry_rate: float | None = None
    if "bist" in active_markets:
        try:
            st_fx, body_fx = http_get(YAHOO_CHART_URL.format(symbol=quote("USDTRY=X", safe="")),
                                      params={"interval": "1d", "range": "5d"})
            if st_fx == 200 and isinstance(body_fx, Mapping):
                res_fx = ((body_fx.get("chart") or {}).get("result") or [])
                if res_fx and isinstance(res_fx[0], Mapping):
                    closes_fx = (((res_fx[0].get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
                    valid_fx = [v for v in (_finite(x) for x in closes_fx) if v is not None and v > 0]
                    if valid_fx:
                        usdtry_rate = round(valid_fx[-1], 4)
        except Exception:  # noqa: BLE001
            pass

    with _daily_state_lock(state_lock_path or learner_dir / ".paper-state.lock"):
        # Önceki durum ve işlenmiş seans kayıtları
        out_path = status_out_path or (learner_dir / "multi_market_status.json")
        prev_doc: dict[str, Any] = {}
        if out_path.is_file():
            try:
                loaded = json.loads(out_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    prev_doc = loaded
            except (OSError, ValueError):
                prev_doc = {}
        prev_markets = prev_doc.get("markets") if isinstance(prev_doc.get("markets"), Mapping) else {}
        superseded = {
            market for market in groups
            if isinstance(prev_markets.get(market), Mapping)
            and str(prev_markets[market].get("last_attempt_utc") or "") > now_iso
        }
        for market in superseded:
            groups.pop(market, None)
        if not groups:
            return prev_doc
        active_markets = tuple(groups)

        state_path = learner_dir / "daily_scan_state.json"
        scan_state = _load_daily_scan_state(state_path)
        processed_open_ts: dict[str, str] = dict(scan_state.get("processed_open_ts") or {})

        con = SCANNER._init_paper_bars_db(bars_db_path)
        markets_report: dict[str, Any] = {}
        eligible_signal_instruments: set[str] = set()
        any_fresh_success = False
        try:
            _init_legacy_processed_table(con)
            pre_existing_close_ts = _existing_1d_close_ts_map(con)
            legacy_processed_sessions = _load_legacy_processed_sessions(con)
            for mkt, insts in groups.items():
                upd, total_bars = 0, 0
                fresh_ready, stale_or_missing, already_processed, eligible_cnt = 0, 0, 0, 0
                latest_fresh_close_dt: datetime | None = None

                for inst in insts:
                    cal, bars_1d, meta = prefetched[inst.instrument_id]
                    # Eski T+1 00:00Z kayıtları damga güncellenmeden ÖNCE kalıcı tabloya işlenir;
                    # böylece süreç damga güncellemesinden sonra yarıda kalsa bile eski seans tekrar işlenmez.
                    legacy_to_record: list[tuple[str, str, str]] = []
                    for b in bars_1d:
                        b_open_u = b.open_ts.astimezone(UTC)
                        b_open_iso = b_open_u.strftime("%Y-%m-%dT%H:%M:%SZ")
                        b_close_iso = b.close_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                        b_legacy_close = (b_open_u + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
                        ex_cts = pre_existing_close_ts.get((inst.instrument_id, b_open_iso))
                        if ex_cts is not None and ex_cts == b_legacy_close and ex_cts != b_close_iso:
                            legacy_to_record.append((inst.instrument_id, b_open_iso, ex_cts))
                            legacy_processed_sessions.add((inst.instrument_id, b_open_iso))
                    if legacy_to_record:
                        _record_legacy_processed_sessions(con, legacy_to_record, now_iso)
                    w, _ = SCANNER._upsert_closed_bars(con, bars_1d, now_utc)
                    if w > 0:
                        upd += 1
                        total_bars += w
                    bars_1w = aggregate_1d_to_1w(bars_1d, now_utc=now_utc)
                    if bars_1w:
                        SCANNER._upsert_closed_bars(con, bars_1w, now_utc)

                    exp_date, _ = expected_latest_closed_session(
                        inst, now_utc=now_utc, meta=meta, calendar_spec=cal
                    )
                    latest_bar = bars_1d[-1] if bars_1d else None
                    is_fresh = (
                        latest_bar is not None
                        and exp_date is not None
                        and latest_bar.open_ts.astimezone(UTC).date() >= exp_date
                    )
                    if not is_fresh:
                        stale_or_missing += 1
                        continue

                    fresh_ready += 1
                    any_fresh_success = True
                    bar_close_u = latest_bar.close_ts.astimezone(UTC)
                    if latest_fresh_close_dt is None or bar_close_u > latest_fresh_close_dt:
                        latest_fresh_close_dt = bar_close_u

                    latest_open_u = latest_bar.open_ts.astimezone(UTC)
                    latest_open_iso = latest_open_u.strftime("%Y-%m-%dT%H:%M:%SZ")
                    latest_close_iso = bar_close_u.strftime("%Y-%m-%dT%H:%M:%SZ")
                    legacy_midnight_close_iso = (latest_open_u + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
                    prev_seen_in_state = processed_open_ts.get(inst.instrument_id) == latest_open_iso
                    existing_close_iso = pre_existing_close_ts.get((inst.instrument_id, latest_open_iso))
                    # Yalnızca eski ertesi gün 00:00Z şemasıyla kayıtlı satırlar "zaten işlenmiş" sayılır;
                    # yeni damgayla DB'ye yazılıp taraması yarıda kalmış bir seans (state kaydedilmemişse) tekrar denenir.
                    prev_seen_legacy_db = (
                        (inst.instrument_id, latest_open_iso) in legacy_processed_sessions
                        or (
                            existing_close_iso is not None
                            and existing_close_iso == legacy_midnight_close_iso
                            and existing_close_iso != latest_close_iso
                        )
                    )
                    if prev_seen_in_state or prev_seen_legacy_db:
                        already_processed += 1
                        processed_open_ts[inst.instrument_id] = latest_open_iso
                    else:
                        eligible_signal_instruments.add(inst.instrument_id)
                        eligible_cnt += 1
                        processed_open_ts[inst.instrument_id] = latest_open_iso

                prev_mkt = prev_markets.get(mkt) if isinstance(prev_markets.get(mkt), Mapping) else {}
                prev_mkt_success = prev_mkt.get("last_successful_data_utc")
                mkt_last_success = now_iso if fresh_ready > 0 else prev_mkt_success
                mkt_status = "ok" if fresh_ready > 0 else ("stale_or_delayed" if upd > 0 else "no_bars")
                markets_report[mkt] = {
                    "target": len(insts),
                    "updated": upd,
                    "bars_written": total_bars,
                    "fresh_ready_count": fresh_ready,
                    "stale_or_missing_count": stale_or_missing,
                    "already_processed_count": already_processed,
                    "eligible_for_signals_count": eligible_cnt,
                    "latest_closed_bar_utc": (
                        latest_fresh_close_dt.strftime("%Y-%m-%dT%H:%M:%SZ") if latest_fresh_close_dt else None
                    ),
                    "last_attempt_utc": now_iso,
                    "last_successful_data_utc": mkt_last_success,
                    "signals_found": 0,
                    "provider": "yahoo_finance_keyless",
                    "status": mkt_status,
                    "note": (
                        f"Anahtarsız 1D: {fresh_ready}/{len(insts)} taze kapanmış, "
                        f"{eligible_cnt} yeni tarama, {stale_or_missing} gecikmiş/eksik, "
                        f"{already_processed} tekrar."
                    ),
                }
        finally:
            con.close()

        # Mevcut açık pozisyonların stop takibi her koşuda çalışır; yeni sinyal taraması yalnız taze enstrümanlarda!
        tracker_res = TRACKER.run_live_paper_step(
            bars_db_path=bars_db_path,
            universe_path=universe_path,
            paper_strategies_path=paper_strategies_path,
            learner_dir=learner_dir,
            markets=active_markets,
            now_utc=now_utc,
            usdtry_rate=usdtry_rate,
            mode=mode,
            scan_new_signals=bool(eligible_signal_instruments),
            eligible_signal_instruments=eligible_signal_instruments,
        )
        emitted_new = int(tracker_res.get("emitted_entry_notifications", 0))

        prior_state_attempt = str(scan_state.get("last_attempt_utc") or "")
        _save_daily_scan_state(
            state_path,
            {
                "schema": "daily_scan_state/1",
                "last_attempt_utc": max(prior_state_attempt, now_iso),
                "processed_open_ts": processed_open_ts,
            },
        )

        merged_markets: dict[str, Any] = dict(prev_markets) if isinstance(prev_markets, Mapping) else {}
        prev_usdtry = usdtry_rate
        if prev_usdtry is None and isinstance(prev_doc.get("usdtry_rate"), (int, float)):
            prev_usdtry = float(prev_doc["usdtry_rate"])
        for market, update in markets_report.items():
            prior = merged_markets.get(market)
            prior_attempt = prior.get("last_attempt_utc") if isinstance(prior, Mapping) else None
            if not isinstance(prior_attempt, str) or prior_attempt <= now_iso:
                merged_markets[market] = update

        prev_top_success = prev_doc.get("last_successful_data_utc")
        top_last_success = max(str(prev_top_success or ""), now_iso) if any_fresh_success else prev_top_success
        top_attempt = max(str(prev_doc.get("last_attempt_utc") or ""), now_iso)

        report = {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": top_attempt,
            "last_attempt_utc": top_attempt,
            "last_successful_data_utc": top_last_success,
            "target_markets": list(active_markets),
            "eligible_signal_instruments": sorted(eligible_signal_instruments),
            "live_execution_disabled": True,
            "api_key_required": False,
            "usdtry_rate": prev_usdtry,
            "emitted_new_signals": emitted_new,
            "paper_tracker": tracker_res,
            "markets": merged_markets,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
        tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, out_path)

    if sync_dest_dir is not None:
        SYNC.sync_readonly_copies(learner_dir, sync_dest_dir)

    return report


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SG-ML-Otonom ABD 30, BIST 30 ve Emtia 9 Günlük Tarayıcı")
    ap.add_argument("--bars-db", type=Path, default=SCANNER.DEFAULT_PAPER_BARS_DB)
    ap.add_argument("--learner-dir", type=Path, default=DEFAULT_LEARNER_DIR)
    ap.add_argument("--status-out", type=Path, default=None)
    ap.add_argument("--sync-dest", type=Path, default=None)
    ap.add_argument("--state-lock", type=Path, default=None)
    ap.add_argument(
        "--markets",
        type=str,
        default="us,bist,commodity",
        help="Virgülle ayrılmış hedef piyasalar: bist | us | commodity",
    )
    ap.add_argument("--mode", type=str, default="paper")
    args = ap.parse_args(list(argv) if argv is not None else None)

    req_markets = tuple(m.strip().lower() for m in str(args.markets).split(",") if m.strip())
    res = run_multi_market_update(
        bars_db_path=args.bars_db,
        learner_dir=args.learner_dir,
        status_out_path=args.status_out,
        sync_dest_dir=args.sync_dest,
        state_lock_path=args.state_lock,
        markets=req_markets,
        mode=args.mode,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
