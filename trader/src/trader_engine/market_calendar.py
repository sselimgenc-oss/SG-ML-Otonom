"""FAZ B Bolum 6, 7 & 8: Coklu piyasa zaman damgasi sozlesmesi, seans/tatil/DST takvim motoru
ve hisse senetlerinde 4H kisa bar politikalari (FULL_BARS_ONLY, SESSION_REMAINDER, SESSION_ALIGNED).

- Yalniz standart kutuphane (zoneinfo, datetime).
- Resmi takvim dogrulanmadan uretim tatilleri uydurulmaz; testler icin acikca etiketlenmis
  FIXTURE takvimleri kullanilir. Uretimde takvim eksikse enstruman guvenli sekilde sinyal disi birakilir.
- Seans disi donemler veri kaybi olarak isaretlenmez; seans ici gercek veri kayiplari gizlenmez.
- Gunluk (1d) ve haftalik (1w) toplama gecerli kalan seans verisini asla kaybetmez.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Mapping, Sequence
from zoneinfo import ZoneInfo

from .errors import ConfigError, DataError

SWING_TRIGGER_TFS: tuple[str, ...] = ("1h", "4h")
SWING_HTF_TFS: tuple[str, ...] = ("4h", "1d", "1w")


class CalendarMissingError(ConfigError):
    """Uretimde dogrulanmis piyasa takvimi bulunmadiginda enstrumani guvenle sinyal disi birakir."""


class FourHourPolicy(str, Enum):
    """Bolum 8: Hisse senetlerinde (orn. ABD 6.5 saatlik RTH) 4H mum olusturma politikalari.

    - FULL_BARS_ONLY    : Yalniz tam 240 dakikalik 4H mumlar tetik sinyali olarak uretilir;
                          kalan 150 dakikalik bar 4H tetiginden dislanir (ama 1d/1w toplamada korunur).
    - SESSION_REMAINDER : 240 dk tam bar + acik sure bilgili 150 dk kalan bar birlikte uretilir
                          (is_partial_session_bar=True, duration_minutes=150).
    - SESSION_ALIGNED   : Seans iki dengeli seans-hizali bloga bolunur (ABD: 09:30-13:00 [210m] +
                          13:00-16:00 [180m]; BIST: 10:00-14:00 [240m] + 14:00-18:00 [240m]).
    """

    FULL_BARS_ONLY = "FULL_BARS_ONLY"
    SESSION_REMAINDER = "SESSION_REMAINDER"
    SESSION_ALIGNED = "SESSION_ALIGNED"


# Piyasa bazinda yapilandirilabilir varsayilan 4H politikalari
DEFAULT_4H_POLICY_BY_MARKET: dict[str, FourHourPolicy] = {
    "CRYPTO_24_7": FourHourPolicy.FULL_BARS_ONLY,
    "BIST_EQUITY": FourHourPolicy.SESSION_ALIGNED,
    "US_EQUITY": FourHourPolicy.SESSION_REMAINDER,
    "CME_COMMODITY": FourHourPolicy.FULL_BARS_ONLY,
}


@dataclass(frozen=True)
class BarTimestamps:
    """Bolum 6: 6 zaman kavraminin acik ayrimi."""

    open_ts: datetime
    close_ts: datetime
    available_ts: datetime
    decision_ts: datetime | None = None
    signal_ts: datetime | None = None
    earliest_actionable_ts: datetime | None = None

    def __post_init__(self) -> None:
        for lbl, dt in (
            ("open_ts", self.open_ts),
            ("close_ts", self.close_ts),
            ("available_ts", self.available_ts),
            ("decision_ts", self.decision_ts),
            ("signal_ts", self.signal_ts),
            ("earliest_actionable_ts", self.earliest_actionable_ts),
        ):
            if dt is not None and (dt.tzinfo is None or dt.utcoffset() is None):
                raise DataError(f"{lbl} tz-bilincli (UTC/IANA) olmali: {dt!r}")
        if self.close_ts <= self.open_ts:
            raise DataError(f"close_ts ({self.close_ts}) <= open_ts ({self.open_ts})")
        if self.available_ts < self.close_ts:
            raise DataError(f"available_ts ({self.available_ts}) < close_ts ({self.close_ts}) — gelecek sizintisi")


@dataclass(frozen=True)
class SessionWindow:
    """Tek bir islem gunu icin UTC'ye cevrilmis seans penceresi."""

    trade_date: date
    open_utc: datetime
    close_utc: datetime
    session_kind: str = "regular"   # "regular" | "early_close" | "extended" | "overnight"
    opening_auction: tuple[datetime, datetime] | None = None
    closing_auction: tuple[datetime, datetime] | None = None
    maintenance_break: tuple[datetime, datetime] | None = None


@dataclass(frozen=True)
class MarketCalendarSpec:
    """Piyasa sinifina ozel seans ve tatil takvimi."""

    calendar_id: str
    market_kind: str                # "crypto" | "bist" | "us_equity" | "commodity"
    timezone_name: str
    regular_open: time
    regular_close: time
    holidays: frozenset[date] = field(default_factory=frozenset)
    early_closes: Mapping[date, time] = field(default_factory=dict)
    opening_auction_start: time | None = None
    closing_auction_end: time | None = None
    extended_pre_open: time | None = None
    extended_post_close: time | None = None
    overnight_open_prev_day: time | None = None
    daily_maintenance_start: time | None = None
    daily_maintenance_end: time | None = None
    is_fixture: bool = False

    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    def is_trading_day(self, d: date) -> bool:
        if self.market_kind == "crypto":
            return True
        if d.weekday() >= 5:
            return False
        return d not in self.holidays

    def session_for_date(self, d: date, *, include_extended: bool = False) -> SessionWindow | None:
        """Belirtilen yerel islem gunu icin UTC seans penceresi dondurur (tatil/hafta sonu => None)."""
        tz = self.tz()
        if self.market_kind == "crypto":
            o = datetime.combine(d, time(0, 0), tzinfo=timezone.utc)
            return SessionWindow(trade_date=d, open_utc=o, close_utc=o + timedelta(days=1), session_kind="regular")

        if not self.is_trading_day(d):
            return None

        if self.market_kind == "commodity" and self.overnight_open_prev_day is not None:
            # Emtia islem gunu onceki gunun aksami baslar (orn. Paz 18:00 ET -> Pzt 17:00 ET)
            prev_day = d - timedelta(days=1)
            open_local = datetime.combine(prev_day, self.overnight_open_prev_day, tzinfo=tz)
            close_t = self.early_closes.get(d, self.regular_close)
            close_local = datetime.combine(d, close_t, tzinfo=tz)
            maint = None
            if self.daily_maintenance_start and self.daily_maintenance_end:
                m0 = datetime.combine(d, self.daily_maintenance_start, tzinfo=tz).astimezone(timezone.utc)
                m1 = datetime.combine(d, self.daily_maintenance_end, tzinfo=tz).astimezone(timezone.utc)
                maint = (m0, m1)
            return SessionWindow(
                trade_date=d,
                open_utc=open_local.astimezone(timezone.utc),
                close_utc=close_local.astimezone(timezone.utc),
                session_kind="early_close" if d in self.early_closes else "overnight",
                maintenance_break=maint,
            )

        open_t = self.extended_pre_open if (include_extended and self.extended_pre_open) else self.regular_open
        close_t = self.early_closes.get(d, self.regular_close)
        if include_extended and self.extended_post_close and d not in self.early_closes:
            close_t = self.extended_post_close

        o_utc = datetime.combine(d, open_t, tzinfo=tz).astimezone(timezone.utc)
        c_utc = datetime.combine(d, close_t, tzinfo=tz).astimezone(timezone.utc)

        op_auc = None
        if self.opening_auction_start is not None:
            op_auc = (
                datetime.combine(d, self.opening_auction_start, tzinfo=tz).astimezone(timezone.utc),
                datetime.combine(d, self.regular_open, tzinfo=tz).astimezone(timezone.utc),
            )
        cl_auc = None
        if self.closing_auction_end is not None and d not in self.early_closes:
            cl_auc = (
                datetime.combine(d, self.regular_close, tzinfo=tz).astimezone(timezone.utc),
                datetime.combine(d, self.closing_auction_end, tzinfo=tz).astimezone(timezone.utc),
            )

        kind = "extended" if include_extended else ("early_close" if d in self.early_closes else "regular")
        return SessionWindow(
            trade_date=d,
            open_utc=o_utc,
            close_utc=c_utc,
            session_kind=kind,
            opening_auction=op_auc,
            closing_auction=cl_auc,
        )

    def classify_timestamp(self, ts_utc: datetime, *, include_extended: bool = False) -> str:
        """Verilen UTC anini siniflandirir:
        'in_session' | 'opening_auction' | 'closing_auction' | 'maintenance_break' | 'off_session'."""
        if ts_utc.tzinfo is None or ts_utc.utcoffset() is None:
            raise DataError("ts_utc tz-bilincli olmali")
        ts_u = ts_utc.astimezone(timezone.utc)
        if self.market_kind == "crypto":
            return "in_session"

        local_dt = ts_u.astimezone(self.tz())
        # Emtia gece seansinda aksam saatleri ertesi islem gunune aittir
        candidate_dates = [local_dt.date()]
        if self.market_kind == "commodity":
            candidate_dates.append(local_dt.date() + timedelta(days=1))

        for d in candidate_dates:
            sw = self.session_for_date(d, include_extended=include_extended)
            if sw is None:
                continue
            if sw.opening_auction and sw.opening_auction[0] <= ts_u < sw.opening_auction[1]:
                return "opening_auction"
            if sw.closing_auction and sw.closing_auction[0] <= ts_u < sw.closing_auction[1]:
                return "closing_auction"
            if sw.maintenance_break and sw.maintenance_break[0] <= ts_u < sw.maintenance_break[1]:
                return "maintenance_break"
            if sw.open_utc <= ts_u < sw.close_utc:
                return "in_session"
        return "off_session"


class CalendarRegistry:
    """Takvim kayit defteri. Uretimde eksik takvim => CalendarMissingError (guvenli sinyal disi birakma)."""

    def __init__(self, calendars: Mapping[str, MarketCalendarSpec] | None = None) -> None:
        self._cals: dict[str, MarketCalendarSpec] = dict(calendars or {})

    def register(self, cal: MarketCalendarSpec) -> None:
        self._cals[cal.calendar_id] = cal

    def get(self, calendar_id: str, *, allow_fixture: bool = False) -> MarketCalendarSpec:
        cal = self._cals.get(calendar_id)
        if cal is None:
            raise CalendarMissingError(
                f"takvim bulunamadi ({calendar_id!r}); ilgili enstruman guvenli sekilde sinyal disi birakildi"
            )
        if cal.is_fixture and not allow_fixture:
            raise CalendarMissingError(
                f"takvim ({calendar_id!r}) yalnizca test fixture'dir; uretimde kullanilamaz"
            )
        return cal


def build_fixture_calendars() -> CalendarRegistry:
    """Testler icin acikca etiketlenmis FIXTURE takvimleri (resmi uretim takvimi yerine gecmez)."""
    reg = CalendarRegistry()
    reg.register(
        MarketCalendarSpec(
            calendar_id="CRYPTO_24_7",
            market_kind="crypto",
            timezone_name="UTC",
            regular_open=time(0, 0),
            regular_close=time(23, 59),
            is_fixture=False,   # Kripto 24/7 UTC evrenseldir
        )
    )
    reg.register(
        MarketCalendarSpec(
            calendar_id="BIST_EQUITY_FIXTURE",
            market_kind="bist",
            timezone_name="Europe/Istanbul",
            regular_open=time(10, 0),
            regular_close=time(18, 0),
            opening_auction_start=time(9, 40),
            closing_auction_end=time(18, 10),
            holidays=frozenset({date(2025, 1, 1), date(2025, 4, 23), date(2025, 5, 19), date(2025, 10, 29)}),
            early_closes={date(2025, 10, 28): time(12, 30)},
            is_fixture=True,
        )
    )
    reg.register(
        MarketCalendarSpec(
            calendar_id="US_EQUITY_FIXTURE",
            market_kind="us_equity",
            timezone_name="America/New_York",
            regular_open=time(9, 30),
            regular_close=time(16, 0),
            extended_pre_open=time(4, 0),
            extended_post_close=time(20, 0),
            holidays=frozenset({date(2025, 1, 1), date(2025, 7, 4), date(2025, 11, 27), date(2025, 12, 25)}),
            early_closes={date(2025, 11, 28): time(13, 0), date(2025, 12, 24): time(13, 0)},
            is_fixture=True,
        )
    )
    reg.register(
        MarketCalendarSpec(
            calendar_id="CME_COMMODITY_FIXTURE",
            market_kind="commodity",
            timezone_name="America/New_York",
            regular_open=time(18, 0),
            regular_close=time(17, 0),
            overnight_open_prev_day=time(18, 0),
            daily_maintenance_start=time(17, 0),
            daily_maintenance_end=time(18, 0),
            holidays=frozenset({date(2025, 1, 1), date(2025, 12, 25)}),
            early_closes={date(2025, 11, 28): time(13, 30)},
            is_fixture=True,
        )
    )
    return reg


def _parse_hhmm(val: str | None) -> time | None:
    if val is None:
        return None
    parts = str(val).strip().split(":")
    if len(parts) != 2:
        raise CalendarMissingError(f"gecersiz saat bicimi (HH:MM beklenir): {val!r}")
    return time(int(parts[0]), int(parts[1]))


def load_production_calendars(calendar_dir: str | Path) -> CalendarRegistry:
    """Resmi borsa tatil JSON dosyalarindan uretim CalendarRegistry yukler (allow_fixture_calendars=False uyumlu).

    Fail-closed: dizin yoksa, JSON bos/bozuksa, kaynak/dogrulama metaverisi eksikse veya
    is_fixture=True isaretli dosya varsa CalendarMissingError yukseltir.
    """
    base = Path(calendar_dir)
    if not base.exists() or not base.is_dir():
        raise CalendarMissingError(f"uretim takvim dizini bulunamadi: {base}")
    files = sorted(base.glob("*.json"))
    if not files:
        raise CalendarMissingError(f"uretim takvim dizininde JSON bulunamadi: {base}")

    reg = CalendarRegistry()
    for p in files:
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CalendarMissingError(f"takvim JSON okunamadi ({p.name}): {exc}") from exc
        if not isinstance(raw, dict) or raw.get("schema") != "market-calendar/1":
            raise CalendarMissingError(f"desteklenmeyen takvim semasi ({p.name})")
        if bool(raw.get("is_fixture", True)):
            raise CalendarMissingError(f"uretim takvim yukleyici fixture dosya kabul etmez: {p.name}")
        if not raw.get("source_url") or not raw.get("verified_date"):
            raise CalendarMissingError(f"takvim resmi kaynak/dogrulama metaverisi eksik: {p.name}")
        ro = _parse_hhmm(raw.get("regular_open"))
        rc = _parse_hhmm(raw.get("regular_close"))
        if ro is None or rc is None:
            raise CalendarMissingError(f"regular_open/regular_close zorunlu: {p.name}")
        # Timezone gecerliligini acilista dogrula (tzdata eksikligini yakala)
        ZoneInfo(str(raw["timezone_name"]))
        holidays = frozenset(date.fromisoformat(d) for d in raw.get("holidays", ()))
        early = {
            date.fromisoformat(k): _parse_hhmm(v)
            for k, v in dict(raw.get("early_closes", {})).items()
        }
        early_clean = {k: v for k, v in early.items() if v is not None}
        reg.register(
            MarketCalendarSpec(
                calendar_id=str(raw["calendar_id"]),
                market_kind=str(raw["market_kind"]),
                timezone_name=str(raw["timezone_name"]),
                regular_open=ro,
                regular_close=rc,
                holidays=holidays,
                early_closes=early_clean,
                opening_auction_start=_parse_hhmm(raw.get("opening_auction_start")),
                closing_auction_end=_parse_hhmm(raw.get("closing_auction_end")),
                extended_pre_open=_parse_hhmm(raw.get("extended_pre_open")),
                extended_post_close=_parse_hhmm(raw.get("extended_post_close")),
                overnight_open_prev_day=_parse_hhmm(raw.get("overnight_open_prev_day")),
                daily_maintenance_start=_parse_hhmm(raw.get("daily_maintenance_start")),
                daily_maintenance_end=_parse_hhmm(raw.get("daily_maintenance_end")),
                is_fixture=False,
            )
        )
    return reg


@dataclass(frozen=True)
class AggregatedBar:
    """4H / 1D / 1W toplama ciktisi (kisa seans barlari icin acik sure metadatasi icerir)."""

    timeframe: str
    open_ts: datetime
    close_ts: datetime
    available_ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    duration_minutes: int
    expected_minutes: int
    is_partial_session_bar: bool
    is_complete: bool = True
    policy: str = ""


def completed_bars_at(bars: Sequence[Any], decision_ts: datetime) -> list[Any]:
    """Bolum 6 nedensellik filtresi: yalniz karar aninda tamamlanmis ve kullanilabilir mumlar."""
    if decision_ts.tzinfo is None or decision_ts.utcoffset() is None:
        raise DataError("decision_ts tz-bilincli olmali")
    d_utc = decision_ts.astimezone(timezone.utc)
    return [
        b for b in bars
        if getattr(b, "is_complete", True)
        and b.close_ts.astimezone(timezone.utc) <= d_utc
        and b.available_ts.astimezone(timezone.utc) <= d_utc
    ]


def _merge_ohlcv(chunk: Sequence[Any], *, tf: str, expected_min: int, policy: str, is_partial: bool) -> AggregatedBar:
    open_ts = chunk[0].open_ts.astimezone(timezone.utc)
    close_ts = chunk[-1].close_ts.astimezone(timezone.utc)
    avail_ts = max(b.available_ts.astimezone(timezone.utc) for b in chunk)
    dur_min = int(round((close_ts - open_ts).total_seconds() / 60.0))
    return AggregatedBar(
        timeframe=tf,
        open_ts=open_ts,
        close_ts=close_ts,
        available_ts=avail_ts,
        open=float(chunk[0].open),
        high=float(max(b.high for b in chunk)),
        low=float(min(b.low for b in chunk)),
        close=float(chunk[-1].close),
        volume=float(sum(b.volume for b in chunk)),
        duration_minutes=dur_min,
        expected_minutes=expected_min,
        is_partial_session_bar=is_partial,
        is_complete=True,
        policy=policy,
    )


_TF_MINUTES_MAP: dict[str, int] = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
    "1w": 10080,
}


def _assert_no_upsampling(bars: Sequence[Any], *, target_tf: str, target_min: int) -> None:
    """Gunluk veya daha buyuk zaman dilimlerinden 4H/1H gibi kucuk bar uretilmesini (upsampling) engeller."""
    for b in bars:
        src_tf = str(getattr(b, "timeframe", "") or "").lower()
        if src_tf in _TF_MINUTES_MAP and _TF_MINUTES_MAP[src_tf] > target_min:
            raise DataError(
                f"upsampling yasak: '{src_tf}' ({_TF_MINUTES_MAP[src_tf]}dk) barindan '{target_tf}' ({target_min}dk) bar uretilemez"
            )
        dur_min = (b.close_ts - b.open_ts).total_seconds() / 60.0
        if dur_min > target_min + 1e-6:
            raise DataError(
                f"upsampling yasak: {dur_min:.1f}dk sureli bardan '{target_tf}' ({target_min}dk) bar uretilemez"
            )


def aggregate_4h_bars(
    intraday_bars: Sequence[Any],
    calendar: MarketCalendarSpec,
    *,
    policy: FourHourPolicy = FourHourPolicy.SESSION_REMAINDER,
) -> list[AggregatedBar]:
    """Bolum 8: 1h (veya alt-seans) mumlarindan piyasa-bilincli 4H bar olusturma.

    - Kripto: 00/04/08/12/16/20 UTC sabit 240 dk bloklari.
    - BIST / ABD / Emtia: Her islem gununun kendi seansi icinde gruplanir (seanslar arasi
      yanlis birlestirme yapilmaz).
    """
    if not intraday_bars:
        return []
    _assert_no_upsampling(intraday_bars, target_tf="4h", target_min=240)
    ordered = sorted(intraday_bars, key=lambda b: b.open_ts)
    out: list[AggregatedBar] = []

    if calendar.market_kind == "crypto":
        buckets: dict[datetime, list[Any]] = {}
        for b in ordered:
            o = b.open_ts.astimezone(timezone.utc)
            bucket_open = o.replace(hour=(o.hour // 4) * 4, minute=0, second=0, microsecond=0)
            buckets.setdefault(bucket_open, []).append(b)
        for bo in sorted(buckets.keys()):
            chunk = buckets[bo]
            dur = int(round((chunk[-1].close_ts - chunk[0].open_ts).total_seconds() / 60.0))
            is_part = dur < 240
            if policy == FourHourPolicy.FULL_BARS_ONLY and is_part:
                continue
            out.append(_merge_ohlcv(chunk, tf="4h", expected_min=240, policy=policy.value, is_partial=is_part))
        return out

    # Seansli piyasalar (BIST, ABD, Emtia): yerel islem gunune gore ayir
    tz = calendar.tz()
    by_trade_date: dict[date, list[Any]] = {}
    for b in ordered:
        loc = b.open_ts.astimezone(tz)
        td = loc.date()
        if calendar.market_kind == "commodity" and calendar.overnight_open_prev_day is not None:
            if loc.time() >= calendar.overnight_open_prev_day:
                td = td + timedelta(days=1)
        by_trade_date.setdefault(td, []).append(b)

    for td in sorted(by_trade_date.keys()):
        day_bars = by_trade_date[td]
        sw = calendar.session_for_date(td)
        if sw is None:
            continue

        if policy == FourHourPolicy.SESSION_ALIGNED:
            # Seansi iki dengeli seans-hizali bloga bol (ABD 6.5s -> ~3.5s + 3s; BIST 8s -> 4s + 4s)
            total_min = int(round((sw.close_utc - sw.open_utc).total_seconds() / 60.0))
            if total_min <= 240:
                chunks = [day_bars]
            else:
                mid_dt = sw.open_utc + timedelta(minutes=(total_min + 30) // 2)
                c1 = [b for b in day_bars if b.open_ts.astimezone(timezone.utc) < mid_dt]
                c2 = [b for b in day_bars if b.open_ts.astimezone(timezone.utc) >= mid_dt]
                chunks = [c for c in (c1, c2) if c]
            for ch in chunks:
                dur = int(round((ch[-1].close_ts - ch[0].open_ts).total_seconds() / 60.0))
                out.append(
                    _merge_ohlcv(ch, tf="4h", expected_min=240, policy=policy.value, is_partial=(dur < 240))
                )
        else:
            # 240 dk (4 saatlik) seans-basi bloklar
            cur_start = sw.open_utc
            while cur_start < sw.close_utc:
                cur_end = min(cur_start + timedelta(hours=4), sw.close_utc)
                ch = [
                    b for b in day_bars
                    if cur_start <= b.open_ts.astimezone(timezone.utc) < cur_end
                ]
                if ch:
                    dur = int(round((ch[-1].close_ts - ch[0].open_ts).total_seconds() / 60.0))
                    is_part = dur < 240
                    if not (policy == FourHourPolicy.FULL_BARS_ONLY and is_part):
                        out.append(
                            _merge_ohlcv(ch, tf="4h", expected_min=240, policy=policy.value, is_partial=is_part)
                        )
                cur_start = cur_end

    return out


def aggregate_daily_weekly(
    intraday_bars: Sequence[Any],
    calendar: MarketCalendarSpec,
    *,
    target_tf: str,
) -> list[AggregatedBar]:
    """Takvim-farkindali 1D ve 1W birlestirme: yarim kalmis gun/hafta barlari asla is_complete=True isaretlenmez."""
    if target_tf not in ("1d", "1w"):
        raise ValueError(f"target_tf 1d veya 1w olmali: {target_tf!r}")
    if not intraday_bars:
        return []
    ordered = sorted(intraday_bars, key=lambda b: b.open_ts)
    tz = calendar.tz()
    buckets: dict[Any, list[Any]] = {}
    for b in ordered:
        local_d = b.open_ts.astimezone(tz).date()
        if target_tf == "1d":
            key = local_d
        else:
            iso = local_d.isocalendar()
            key = (iso.year, iso.week)
        buckets.setdefault(key, []).append(b)

    out: list[AggregatedBar] = []
    for key in sorted(buckets):
        ch = buckets[key]
        dur = sum(int(round((b.close_ts - b.open_ts).total_seconds() / 60.0)) for b in ch)
        if target_tf == "1d":
            sess = calendar.session_for_date(key)
            if sess is not None:
                exp_min = int(round((sess.close_utc - sess.open_utc).total_seconds() / 60.0))
                complete = ch[-1].close_ts >= sess.close_utc
            else:
                exp_min = dur
                complete = True
        else:
            # Haftanin son islem gununun kapanisina ulasildi mi?
            first_d = ch[0].open_ts.astimezone(tz).date()
            monday = first_d - timedelta(days=first_d.weekday())
            week_days = [monday + timedelta(days=i) for i in range(7)]
            trading_sessions = [calendar.session_for_date(wd) for wd in week_days]
            valid_sessions = [s for s in trading_sessions if s is not None]
            if valid_sessions:
                last_sess = max(valid_sessions, key=lambda s: s.close_utc)
                exp_min = sum(int(round((s.close_utc - s.open_utc).total_seconds() / 60.0)) for s in valid_sessions)
                complete = ch[-1].close_ts >= last_sess.close_utc
            else:
                exp_min = dur
                complete = True
        bar = _merge_ohlcv(ch, tf=target_tf, expected_min=exp_min, policy="SESSION_COMPLETE", is_partial=not complete)
        if not complete:
            bar = AggregatedBar(
                timeframe=bar.timeframe,
                open_ts=bar.open_ts,
                close_ts=bar.close_ts,
                available_ts=bar.available_ts,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume=bar.volume,
                duration_minutes=bar.duration_minutes,
                expected_minutes=bar.expected_minutes,
                is_partial_session_bar=True,
                is_complete=False,
                policy=bar.policy,
            )
        out.append(bar)
    return out

def aggregate_1h_bars(
    intraday_bars: Sequence[Any],
    calendar: MarketCalendarSpec,
    *,
    policy: FourHourPolicy = FourHourPolicy.SESSION_REMAINDER,
) -> list[AggregatedBar]:
    """Seans-farkindali 1H birlestirme (ozellikle ABD 6.5 saatlik normal seansta 30 dk kalan barin acikca korunmasi)."""
    if not intraday_bars:
        return []
    _assert_no_upsampling(intraday_bars, target_tf="1h", target_min=60)
    ordered = sorted(intraday_bars, key=lambda b: b.open_ts)
    by_day: dict[date, list[Any]] = {}
    tz = calendar.tz()
    for b in ordered:
        d = b.open_ts.astimezone(tz).date()
        by_day.setdefault(d, []).append(b)

    out: list[AggregatedBar] = []
    for d in sorted(by_day):
        day_bars = by_day[d]
        chunks: list[list[Any]] = []
        cur: list[Any] = []
        cur_min = 0
        for b in day_bars:
            m = int(round((b.close_ts - b.open_ts).total_seconds() / 60.0))
            if cur and cur_min + m > 60:
                chunks.append(cur)
                cur, cur_min = [], 0
            cur.append(b)
            cur_min += m
            if cur_min == 60:
                chunks.append(cur)
                cur, cur_min = [], 0
        if cur:
            chunks.append(cur)

        for ch in chunks:
            dur = sum(int(round((b.close_ts - b.open_ts).total_seconds() / 60.0)) for b in ch)
            is_partial = dur < 60
            if policy == FourHourPolicy.FULL_BARS_ONLY and is_partial:
                continue
            out.append(_merge_ohlcv(ch, tf="1h", expected_min=60, policy=policy.value, is_partial=is_partial))
    return out
