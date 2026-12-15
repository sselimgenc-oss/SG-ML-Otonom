"""FAZ B Bolum 9 & 10: Saglayicidan bagimsiz piyasa veri adaptoru (MarketDataAdapter),
15 alanli ortak MarketBar sozlesmesi, yerel dosya/cevrimdisi test adaptorleri ve
kapsamli veri dogrulugu / nedensellik denetleyicisi.

- Hicbir dis ag cagrisi yapmaz.
- Eksik veri icin fiyat uydurmaz.
- Seans disi donemleri veri kaybi saymaz; seans ici gercek eksikleri gizlemez.
"""
from __future__ import annotations

import csv
import json
import math
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..errors import DataError
from ..market_calendar import MarketCalendarSpec, completed_bars_at

SWING_HOLDOUT_START = datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc)

_ADAPTER_TF_MIN: dict[str, int] = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
    "1w": 10080,
}


def assert_not_in_swing_holdout(ts: datetime, *, allow_holdout: bool = False) -> None:
    """FAZ D/E holdout kilidi: 2026-05-01 UTC ve sonrasi acik izin olmadan okunamaz/kullanilamaz."""
    if allow_holdout:
        return
    t_utc = ts.astimezone(timezone.utc) if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    if t_utc >= SWING_HOLDOUT_START:
        raise DataError(
            f"holdout_locked: {t_utc.isoformat()} >= {SWING_HOLDOUT_START.isoformat()} (holdout donemine erisim yasak)"
        )


@dataclass(frozen=True)
class MarketBar:
    """Bolum 9: 15 alanli saglayicidan bagimsiz ortak piyasa mumu sozlesmesi."""

    instrument_id: str
    provider: str
    timeframe: str
    open_ts: datetime
    close_ts: datetime
    available_ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    currency: str
    adjustment_type: str = "raw"            # "raw" | "split_adjusted" | "total_return" | "back_adjusted_roll"
    is_complete: bool = True
    quality_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class DataQualityReport:
    """Bolum 10 veri kalite ve nedensellik denetim raporu."""

    instrument_id: str
    total_bars: int
    valid_bars: int
    issues: tuple[dict[str, Any], ...] = ()
    missing_in_session_slots: tuple[datetime, ...] = ()
    duplicate_timestamps: tuple[datetime, ...] = ()
    out_of_order_count: int = 0
    is_clean: bool = True


def validate_bars(
    bars: Sequence[MarketBar],
    *,
    decision_ts: datetime | None = None,
    calendar: MarketCalendarSpec | None = None,
    expected_step_minutes: int | None = None,
    allow_negative_price: bool = False,
    allow_zero_volume: bool = True,
) -> DataQualityReport:
    """Bolum 10: NaN/Inf, negatif fiyat, OHLC tutarliligi, negatif hacim, yinelenen/sirasiz ts,
    yarim mum, gecikmeli/gelecek ts, yanlis/naive TZ, eksik seans, split/rollover bayraklari."""
    if not bars:
        return DataQualityReport(instrument_id="", total_bars=0, valid_bars=0, is_clean=True)

    inst_id = bars[0].instrument_id
    issues: list[dict[str, Any]] = []
    seen_open: set[datetime] = set()
    dup_ts: list[datetime] = []
    out_of_order = 0
    valid_cnt = 0
    prev_open: datetime | None = None

    d_utc = decision_ts.astimezone(timezone.utc) if (decision_ts and decision_ts.tzinfo) else None

    for idx, b in enumerate(bars):
        row_flags: list[str] = []

        # 1. Timezone kontrolu
        for nm, dt in (("open_ts", b.open_ts), ("close_ts", b.close_ts), ("available_ts", b.available_ts)):
            if dt.tzinfo is None or dt.utcoffset() is None:
                row_flags.append(f"naive_timezone:{nm}")

        if not any(f.startswith("naive_timezone") for f in row_flags):
            o_u = b.open_ts.astimezone(timezone.utc)
            c_u = b.close_ts.astimezone(timezone.utc)
            a_u = b.available_ts.astimezone(timezone.utc)

            if c_u <= o_u:
                row_flags.append("close_le_open")
            if a_u < c_u:
                row_flags.append("available_before_close")
            if d_utc is not None:
                if c_u > d_utc:
                    row_flags.append("future_timestamp")
                elif a_u > d_utc:
                    row_flags.append("delayed_data_unavailable_at_decision")

            # Yinelenen ve sirasiz timestamp
            if o_u in seen_open:
                row_flags.append("duplicate_timestamp")
                dup_ts.append(o_u)
            else:
                seen_open.add(o_u)
            if prev_open is not None and o_u < prev_open:
                row_flags.append("out_of_order")
                out_of_order += 1
            prev_open = o_u

        # 2. NaN / Inf & fiyat gecerliligi
        vals = (b.open, b.high, b.low, b.close, b.volume)
        if any(not math.isfinite(v) for v in vals):
            row_flags.append("nan_or_inf")
        else:
            if not allow_negative_price and any(v <= 0.0 for v in (b.open, b.high, b.low, b.close)):
                row_flags.append("non_positive_price")
            if b.high < max(b.open, b.close) or b.low > min(b.open, b.close) or b.high < b.low:
                row_flags.append("invalid_ohlc_relation")
            if b.volume < 0.0 or (not allow_zero_volume and b.volume == 0.0):
                row_flags.append("invalid_volume")

        # 3. Yarim mum kontrolu
        if not b.is_complete:
            row_flags.append("incomplete_bar")

        if row_flags:
            issues.append({"index": idx, "open_ts": b.open_ts.isoformat(), "flags": row_flags})
        else:
            valid_cnt += 1

    # 4. Seans ici eksik mum tespiti (seans disi donemler ASLA eksik sayilmaz!)
    missing_slots: list[datetime] = []
    if calendar is not None and expected_step_minutes is not None and len(seen_open) >= 2:
        sorted_ts = sorted(seen_open)
        step = timedelta(minutes=expected_step_minutes)
        cur = sorted_ts[0] + step
        end_ts = sorted_ts[-1]
        while cur < end_ts:
            if cur not in seen_open:
                state = calendar.classify_timestamp(cur)
                if state == "in_session":
                    missing_slots.append(cur)
            cur += step

    is_clean = (len(issues) == 0 and len(missing_slots) == 0)
    return DataQualityReport(
        instrument_id=inst_id,
        total_bars=len(bars),
        valid_bars=valid_cnt,
        issues=tuple(issues),
        missing_in_session_slots=tuple(missing_slots),
        duplicate_timestamps=tuple(dup_ts),
        out_of_order_count=out_of_order,
        is_clean=is_clean,
    )


class MarketDataAdapter(ABC):
    """Saglayicidan bagimsiz piyasa veri arayuzu."""

    provider_id: str = "abstract"

    @abstractmethod
    def read_history(
        self,
        instrument_id: str,
        timeframe: str,
        start_utc: datetime,
        end_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        """Belirtilen aralikta kronolojik ve (decision_ts verilmisse) nedensel mumlari dondurur."""

    def last_completed_bar(
        self,
        instrument_id: str,
        timeframe: str,
        *,
        decision_ts: datetime,
        lookback_days: int = 30,
    ) -> MarketBar | None:
        hist = self.read_history(
            instrument_id,
            timeframe,
            decision_ts - timedelta(days=lookback_days),
            decision_ts,
            decision_ts=decision_ts,
        )
        done = completed_bars_at(hist, decision_ts)
        return done[-1] if done else None

    @abstractmethod
    def incremental_update(
        self,
        instrument_id: str,
        timeframe: str,
        since_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        """Son bilinen zamandan sonraki yeni tamamlanmis mumlari dondurur."""

    def check_freshness(
        self,
        instrument_id: str,
        timeframe: str,
        *,
        decision_ts: datetime,
        max_staleness: timedelta,
        calendar: MarketCalendarSpec | None = None,
    ) -> dict[str, Any]:
        """Veri tazeligini denetler; seans disi donemde yanlis bayatlik alarmi vermez."""
        if calendar is not None and calendar.classify_timestamp(decision_ts) != "in_session":
            return {"fresh": True, "reason": "off_session", "last_close_ts": None, "staleness_sec": 0.0}
        last = self.last_completed_bar(instrument_id, timeframe, decision_ts=decision_ts)
        if last is None:
            return {"fresh": False, "reason": "no_completed_bar", "last_close_ts": None, "staleness_sec": None}
        lag = (decision_ts.astimezone(timezone.utc) - last.close_ts.astimezone(timezone.utc)).total_seconds()
        return {
            "fresh": lag <= max_staleness.total_seconds(),
            "reason": "ok" if lag <= max_staleness.total_seconds() else "stale_in_session",
            "last_close_ts": last.close_ts.isoformat(),
            "staleness_sec": round(lag, 2),
        }


class OfflineFixtureMarketDataAdapter(MarketDataAdapter):
    """Cevrimdisi bellek-ici test adaptoru (sifir ag cagrisi)."""

    provider_id: str = "offline_fixture"

    def __init__(self, bars: Sequence[MarketBar] = ()) -> None:
        self._store: dict[tuple[str, str], list[MarketBar]] = {}
        self.ingest(bars)

    def ingest(self, bars: Sequence[MarketBar]) -> None:
        for b in bars:
            key = (b.instrument_id, b.timeframe)
            self._store.setdefault(key, []).append(b)
        for key in self._store:
            self._store[key].sort(key=lambda x: x.open_ts)

    def read_history(
        self,
        instrument_id: str,
        timeframe: str,
        start_utc: datetime,
        end_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        s_u = start_utc.astimezone(timezone.utc)
        e_u = end_utc.astimezone(timezone.utc)
        rows = [
            b for b in self._store.get((instrument_id, timeframe), [])
            if s_u <= b.open_ts.astimezone(timezone.utc) < e_u
        ]
        if decision_ts is not None:
            rows = completed_bars_at(rows, decision_ts)
        return rows

    def incremental_update(
        self,
        instrument_id: str,
        timeframe: str,
        since_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        s_u = since_utc.astimezone(timezone.utc)
        rows = [
            b for b in self._store.get((instrument_id, timeframe), [])
            if b.open_ts.astimezone(timezone.utc) > s_u
        ]
        if decision_ts is not None:
            rows = completed_bars_at(rows, decision_ts)
        return rows


class LocalFileMarketDataAdapter(MarketDataAdapter):
    """Yerel CSV dosyalari uzerinden calisan saglayicidan bagimsiz dosya adaptoru."""

    provider_id: str = "local_csv"

    def __init__(self, root_dir: Path | str) -> None:
        self.root_dir = Path(root_dir)

    def _csv_path(self, instrument_id: str, timeframe: str) -> Path:
        safe = instrument_id.replace(":", "_").replace("/", "_")
        return self.root_dir / f"{safe}_{timeframe}.csv"

    def _load_all(self, instrument_id: str, timeframe: str) -> list[MarketBar]:
        p = self._csv_path(instrument_id, timeframe)
        if not p.exists():
            return []
        out: list[MarketBar] = []
        with p.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                out.append(
                    MarketBar(
                        instrument_id=row.get("instrument_id") or instrument_id,
                        provider=row.get("provider") or self.provider_id,
                        timeframe=row.get("timeframe") or timeframe,
                        open_ts=datetime.fromisoformat(row["open_ts"].replace("Z", "+00:00")),
                        close_ts=datetime.fromisoformat(row["close_ts"].replace("Z", "+00:00")),
                        available_ts=datetime.fromisoformat(row["available_ts"].replace("Z", "+00:00")),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row["volume"]),
                        currency=row.get("currency", "USD"),
                        adjustment_type=row.get("adjustment_type", "raw"),
                        is_complete=str(row.get("is_complete", "true")).lower() == "true",
                        quality_flags=tuple(f for f in row.get("quality_flags", "").split(";") if f),
                    )
                )
        out.sort(key=lambda b: b.open_ts)
        return out

    def read_history(
        self,
        instrument_id: str,
        timeframe: str,
        start_utc: datetime,
        end_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        s_u = start_utc.astimezone(timezone.utc)
        e_u = end_utc.astimezone(timezone.utc)
        rows = [
            b for b in self._load_all(instrument_id, timeframe)
            if s_u <= b.open_ts.astimezone(timezone.utc) < e_u
        ]
        if decision_ts is not None:
            rows = completed_bars_at(rows, decision_ts)
        return rows

    def incremental_update(
        self,
        instrument_id: str,
        timeframe: str,
        since_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        s_u = since_utc.astimezone(timezone.utc)
        rows = [
            b for b in self._load_all(instrument_id, timeframe)
            if b.open_ts.astimezone(timezone.utc) > s_u
        ]
        if decision_ts is not None:
            rows = completed_bars_at(rows, decision_ts)
        return rows


# =============================================================================
# FAZ D1 — SAGLAYICI AYRISTIRICILARI (AG CAGRISI YOK) & KALICI SQLITE DEPOSU
# =============================================================================


def _tf_timedelta(timeframe: str) -> timedelta:
    tf = timeframe.lower()
    if tf not in _ADAPTER_TF_MIN:
        raise DataError(f"desteklenmeyen zaman dilimi: {timeframe!r}")
    return timedelta(minutes=_ADAPTER_TF_MIN[tf])


def parse_binance_kline_rows(
    rows: Sequence[Sequence[Any]],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USDT",
    provider: str = "binance_public",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """Resmi Binance Vision CSV / REST kline satirlarini kanonik MarketBar listesine cevirir.

    Milisaniye (13 hane) ve 2025+ Binance Spot mikrosaniye (16 hane) zaman damgalarini destekler.
    """
    step = _tf_timedelta(timeframe)
    out: list[MarketBar] = []
    for r in rows:
        if len(r) < 6:
            raise DataError(f"eksik Binance kline satiri: {r!r}")
        raw_ts = int(r[0])
        sec = raw_ts / 1_000_000.0 if raw_ts >= 10**15 else raw_ts / 1_000.0
        open_ts = datetime.fromtimestamp(sec, tz=timezone.utc)
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=float(r[1]),
                high=float(r[2]),
                low=float(r[3]),
                close=float(r[4]),
                volume=float(r[5]),
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=(),
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_alpaca_bars_payload(
    bars_list: Sequence[Mapping[str, Any]],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USD",
    feed: str = "sip",
    adjustment: str = "all",
    provider: str = "alpaca_basic",
) -> list[MarketBar]:
    """Resmi Alpaca Market Data v2 JSON bar listesini kanonik MarketBar listesine cevirir.

    DENETIM-10 TOS uyumu: Alpaca Basic uzerinde SIP verisi 15 dakika gecikmelidir; bu nedenle
    feed='sip' iken available_ts = close_ts + 15 dk yazilir (nedensellik hilesi onlenir).
    """
    step = _tf_timedelta(timeframe)
    feed_l = feed.lower()
    delay = timedelta(minutes=15) if feed_l == "sip" else timedelta(0)
    adj_map = {"all": "total_return", "split": "split_adjusted", "dividend": "dividend_adjusted", "raw": "raw"}
    adj_type = adj_map.get(adjustment.lower(), adjustment.lower())
    qflags = ("alpaca_sip_15m_delayed",) if feed_l == "sip" else ()

    out: list[MarketBar] = []
    for item in bars_list:
        open_ts = datetime.fromisoformat(str(item["t"]).replace("Z", "+00:00")).astimezone(timezone.utc)
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts + delay,
                open=float(item["o"]),
                high=float(item["h"]),
                low=float(item["l"]),
                close=float(item["c"]),
                volume=float(item["v"]),
                currency=currency,
                adjustment_type=adj_type,
                is_complete=True,
                quality_flags=qflags,
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_bist_eod_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    instrument_id: str,
    calendar: MarketCalendarSpec,
    currency: str = "TRY",
    provider: str = "bist_datastore",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """BIST resmi EOD (1D) satirlarini resmi BIST takvimine (yarim gun 13:00 TRT dahil) hizalar."""
    out: list[MarketBar] = []
    for item in rows:
        td = date.fromisoformat(str(item["date"])[:10])
        sess = calendar.session_for_date(td)
        if sess is None:
            continue  # Tatil/hafta sonu gununde bar uretilmez
        qflags = ("bist_half_day",) if sess.session_kind == "early_close" else ()
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe="1d",
                open_ts=sess.open_utc,
                close_ts=sess.close_utc,
                available_ts=sess.close_utc,
                open=float(item["open"]),
                high=float(item["high"]),
                low=float(item["low"]),
                close=float(item["close"]),
                volume=float(item["volume"]),
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=qflags,
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_okx_candle_rows(
    rows: Sequence[Sequence[Any]],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USDT",
    provider: str = "okx_public",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """Resmi OKX V5 public candle satirlarini ([ts_ms, o, h, l, c, vol, ..., confirm]) MarketBar'a cevirir.

    confirm=='0' (henuz kapanmamis mum) nedensellik geregi atlanir.
    """
    step = _tf_timedelta(timeframe)
    out: list[MarketBar] = []
    for r in rows:
        if len(r) < 6:
            raise DataError(f"eksik OKX candle satiri: {r!r}")
        if len(r) >= 9 and str(r[8]) == "0":
            continue
        open_ts = datetime.fromtimestamp(int(r[0]) / 1000.0, tz=timezone.utc)
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=float(r[1]),
                high=float(r[2]),
                low=float(r[3]),
                close=float(r[4]),
                volume=float(r[5]),
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=(),
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_kraken_ohlc_rows(
    rows: Sequence[Sequence[Any]],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USDT",
    provider: str = "kraken_public",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """Resmi Kraken Public /0/public/OHLC satirlarini ([ts_sec, o, h, l, c, vwap, vol, count]) cevirir."""
    step = _tf_timedelta(timeframe)
    out: list[MarketBar] = []
    for r in rows:
        if len(r) < 7:
            raise DataError(f"eksik Kraken OHLC satiri: {r!r}")
        open_ts = datetime.fromtimestamp(int(r[0]), tz=timezone.utc)
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=float(r[1]),
                high=float(r[2]),
                low=float(r[3]),
                close=float(r[4]),
                volume=float(r[6]),
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=(),
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_kucoin_candle_rows(
    rows: Sequence[Sequence[Any]],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USDT",
    provider: str = "kucoin_public",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """Resmi KuCoin Public /api/v1/market/candles satirlarini cevirir.

    KuCoin kolon sirasi: [ts_sec, open, close, high, low, volume, turnover].
    """
    step = _tf_timedelta(timeframe)
    out: list[MarketBar] = []
    for r in rows:
        if len(r) < 6:
            raise DataError(f"eksik KuCoin candle satiri: {r!r}")
        open_ts = datetime.fromtimestamp(int(r[0]), tz=timezone.utc)
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=float(r[1]),
                high=float(r[3]),
                low=float(r[4]),
                close=float(r[2]),
                volume=float(r[5]),
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=(),
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_dukascopy_ohlc_rows(
    rows: Sequence[Any],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USD",
    price_scale: float = 1.0,
    provider: str = "dukascopy_public",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """Dukascopy tarihsel OHLC verilerini (dict veya [ts_ms, o, h, l, c, vol]) MarketBar'a cevirir.

    COFFEECMDUSX gibi USX cent bazli enstrumanlar price_scale=0.01 ile USD'ye olceklenir.
    """
    if not math.isfinite(price_scale) or price_scale <= 0.0:
        raise DataError(f"gecersiz price_scale: {price_scale!r}")
    step = _tf_timedelta(timeframe)
    qflags = ("price_scaled_to_usd",) if price_scale != 1.0 else ()
    out: list[MarketBar] = []
    for item in rows:
        if isinstance(item, Mapping):
            ts_raw = item["open_ts"]
            if isinstance(ts_raw, datetime):
                open_ts = ts_raw.astimezone(timezone.utc) if ts_raw.tzinfo else ts_raw.replace(tzinfo=timezone.utc)
            elif isinstance(ts_raw, (int, float)):
                open_ts = datetime.fromtimestamp(float(ts_raw) / 1000.0, tz=timezone.utc)
            else:
                open_ts = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00")).astimezone(timezone.utc)
            o = float(item["open"]) * price_scale
            h = float(item["high"]) * price_scale
            l = float(item["low"]) * price_scale
            c = float(item["close"]) * price_scale
            v = float(item.get("volume", 0.0))
        elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)):
            if len(item) < 6:
                raise DataError(f"eksik Dukascopy OHLC satiri: {item!r}")
            open_ts = datetime.fromtimestamp(float(item[0]) / 1000.0, tz=timezone.utc)
            o = float(item[1]) * price_scale
            h = float(item[2]) * price_scale
            l = float(item[3]) * price_scale
            c = float(item[4]) * price_scale
            v = float(item[5])
        else:
            raise DataError(f"desteklenmeyen Dukascopy satir tipi: {type(item).__name__}")
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=o,
                high=h,
                low=l,
                close=c,
                volume=v,
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=qflags,
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


def parse_oanda_candles_payload(
    candles: Sequence[Mapping[str, Any]],
    *,
    instrument_id: str,
    timeframe: str,
    currency: str = "USD",
    price_key: str = "mid",
    provider: str = "oanda_practice",
    adjustment_type: str = "raw",
) -> list[MarketBar]:
    """OANDA v20 /candles JSON mumlarini MarketBar listesine cevirir; complete=False mumlari atlar."""
    step = _tf_timedelta(timeframe)
    out: list[MarketBar] = []
    for item in candles:
        if not bool(item.get("complete", False)):
            continue
        if price_key not in item or not isinstance(item[price_key], Mapping):
            raise DataError(f"OANDA mumunda '{price_key}' alani eksik: {item!r}")
        px = item[price_key]
        open_ts = datetime.fromisoformat(str(item["time"]).replace("Z", "+00:00")).astimezone(timezone.utc)
        close_ts = open_ts + step
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe=timeframe.lower(),
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=float(px["o"]),
                high=float(px["h"]),
                low=float(px["l"]),
                close=float(px["c"]),
                volume=float(item.get("volume", 0.0)),
                currency=currency,
                adjustment_type=adjustment_type,
                is_complete=True,
                quality_flags=(),
            )
        )
    out.sort(key=lambda b: b.open_ts)
    return out


class SQLiteBarMarketDataAdapter(MarketDataAdapter):
    """FAZ D1: Saglayicidan bagimsiz kalici SQLite OHLCV + kurumsal aksiyon deposu.

    - Idempotent upsert (PRIMARY KEY: instrument_id, timeframe, open_ts).
    - Varsayilan olarak enforce_holdout_lock=True ile >= 2026-05-01 UTC erisimini reddeder.
    - Saf stdlib sqlite3 (agir kutuphane import etmez).
    """

    provider_id: str = "sqlite_bar_store"

    def __init__(self, db_path: str | Path, *, enforce_holdout_lock: bool = True) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.enforce_holdout_lock = bool(enforce_holdout_lock)
        self._con = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self) -> None:
        self._con.executescript(
            """
            CREATE TABLE IF NOT EXISTS market_bars (
                instrument_id TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                open_ts TEXT NOT NULL,
                close_ts TEXT NOT NULL,
                available_ts TEXT NOT NULL,
                provider TEXT NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                currency TEXT NOT NULL,
                adjustment_type TEXT NOT NULL,
                is_complete INTEGER NOT NULL,
                quality_flags TEXT NOT NULL,
                PRIMARY KEY (instrument_id, timeframe, open_ts)
            );
            CREATE INDEX IF NOT EXISTS idx_bars_lookup
                ON market_bars (instrument_id, timeframe, open_ts);
            CREATE TABLE IF NOT EXISTS corporate_actions (
                instrument_id TEXT NOT NULL,
                action_date TEXT NOT NULL,
                action_type TEXT NOT NULL,
                value REAL NOT NULL,
                metadata_json TEXT NOT NULL,
                PRIMARY KEY (instrument_id, action_date, action_type)
            );
            """
        )
        self._con.commit()

    def close(self) -> None:
        self._con.close()

    def upsert_bars(self, bars: Sequence[MarketBar], *, reject_holdout: bool | None = None) -> int:
        check_ho = self.enforce_holdout_lock if reject_holdout is None else bool(reject_holdout)
        rows = []
        for b in bars:
            if check_ho:
                assert_not_in_swing_holdout(b.open_ts)
                assert_not_in_swing_holdout(b.close_ts)
            rows.append((
                b.instrument_id,
                b.timeframe.lower(),
                b.open_ts.astimezone(timezone.utc).isoformat(),
                b.close_ts.astimezone(timezone.utc).isoformat(),
                b.available_ts.astimezone(timezone.utc).isoformat(),
                b.provider,
                float(b.open),
                float(b.high),
                float(b.low),
                float(b.close),
                float(b.volume),
                b.currency,
                b.adjustment_type,
                1 if b.is_complete else 0,
                json.dumps(list(b.quality_flags)),
            ))
        with self._con:
            self._con.executemany(
                """
                INSERT INTO market_bars (
                    instrument_id, timeframe, open_ts, close_ts, available_ts, provider,
                    open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(instrument_id, timeframe, open_ts) DO UPDATE SET
                    close_ts=excluded.close_ts,
                    available_ts=excluded.available_ts,
                    provider=excluded.provider,
                    open=excluded.open,
                    high=excluded.high,
                    low=excluded.low,
                    close=excluded.close,
                    volume=excluded.volume,
                    currency=excluded.currency,
                    adjustment_type=excluded.adjustment_type,
                    is_complete=excluded.is_complete,
                    quality_flags=excluded.quality_flags
                """,
                rows,
            )
        return len(rows)

    def record_corporate_action(
        self,
        *,
        instrument_id: str,
        action_date: date,
        action_type: str,
        value: float,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        with self._con:
            self._con.execute(
                """
                INSERT INTO corporate_actions (instrument_id, action_date, action_type, value, metadata_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(instrument_id, action_date, action_type) DO UPDATE SET
                    value=excluded.value,
                    metadata_json=excluded.metadata_json
                """,
                (instrument_id, action_date.isoformat(), action_type, float(value), json.dumps(dict(metadata or {}))),
            )

    def list_corporate_actions(self, instrument_id: str) -> list[dict[str, Any]]:
        cur = self._con.execute(
            "SELECT action_date, action_type, value, metadata_json FROM corporate_actions "
            "WHERE instrument_id=? ORDER BY action_date ASC",
            (instrument_id,),
        )
        return [
            {"action_date": r[0], "action_type": r[1], "value": float(r[2]), "metadata": json.loads(r[3])}
            for r in cur.fetchall()
        ]

    @staticmethod
    def _row_to_bar(r: tuple[Any, ...]) -> MarketBar:
        return MarketBar(
            instrument_id=str(r[0]),
            timeframe=str(r[1]),
            open_ts=datetime.fromisoformat(str(r[2])),
            close_ts=datetime.fromisoformat(str(r[3])),
            available_ts=datetime.fromisoformat(str(r[4])),
            provider=str(r[5]),
            open=float(r[6]),
            high=float(r[7]),
            low=float(r[8]),
            close=float(r[9]),
            volume=float(r[10]),
            currency=str(r[11]),
            adjustment_type=str(r[12]),
            is_complete=bool(r[13]),
            quality_flags=tuple(json.loads(str(r[14]))),
        )

    def read_history(
        self,
        instrument_id: str,
        timeframe: str,
        start_utc: datetime,
        end_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        if self.enforce_holdout_lock:
            assert_not_in_swing_holdout(start_utc)
            if end_utc.astimezone(timezone.utc) > SWING_HOLDOUT_START:
                assert_not_in_swing_holdout(end_utc)
            if decision_ts is not None:
                assert_not_in_swing_holdout(decision_ts)
        s_iso = start_utc.astimezone(timezone.utc).isoformat()
        e_iso = end_utc.astimezone(timezone.utc).isoformat()
        cur = self._con.execute(
            """
            SELECT instrument_id, timeframe, open_ts, close_ts, available_ts, provider,
                   open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags
            FROM market_bars
            WHERE instrument_id=? AND timeframe=? AND open_ts>=? AND open_ts<?
            ORDER BY open_ts ASC
            """,
            (instrument_id, timeframe.lower(), s_iso, e_iso),
        )
        rows = [self._row_to_bar(r) for r in cur.fetchall()]
        if self.enforce_holdout_lock:
            rows = [b for b in rows if b.close_ts.astimezone(timezone.utc) < SWING_HOLDOUT_START]
        if decision_ts is not None:
            rows = completed_bars_at(rows, decision_ts)
        return rows

    def incremental_update(
        self,
        instrument_id: str,
        timeframe: str,
        since_utc: datetime,
        *,
        decision_ts: datetime | None = None,
    ) -> list[MarketBar]:
        if self.enforce_holdout_lock:
            assert_not_in_swing_holdout(since_utc)
            if decision_ts is not None:
                assert_not_in_swing_holdout(decision_ts)
        s_iso = since_utc.astimezone(timezone.utc).isoformat()
        cur = self._con.execute(
            """
            SELECT instrument_id, timeframe, open_ts, close_ts, available_ts, provider,
                   open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags
            FROM market_bars
            WHERE instrument_id=? AND timeframe=? AND open_ts>?
            ORDER BY open_ts ASC
            """,
            (instrument_id, timeframe.lower(), s_iso),
        )
        rows = [self._row_to_bar(r) for r in cur.fetchall()]
        if self.enforce_holdout_lock:
            rows = [b for b in rows if b.close_ts.astimezone(timezone.utc) < SWING_HOLDOUT_START]
        if decision_ts is not None:
            rows = completed_bars_at(rows, decision_ts)
        return rows
