"""FAZ B Bolum 4 & 5: Coklu piyasa enstruman kimligi, metadata, tarihsel endeks uyeligi
ve saglayicidan bagimsiz evren (universe) semasi.

- Varlik sinifi (AssetClass) ile islem goren urun turu (InstrumentType) kesin olarak ayrilir.
- BIST30 bir endeks uyeligidir (IndexMembership), tek basina varlik sinifi degildir.
- TRY, USD ve USDT birbirine esit varsayilmaz (QuoteCurrency ayrimi zorunludur).
- Mevcut Binance odakli SymbolRules sozlesmesi geriye uyumlu olarak korunur.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Mapping, Sequence

from .errors import ConfigError
from .types import SymbolRules


class AssetClass(str, Enum):
    EQUITY = "equity"
    CRYPTO = "crypto"
    COMMODITY = "commodity"


class InstrumentType(str, Enum):
    BIST_EQUITY = "bist_equity"
    US_EQUITY = "us_equity"
    CRYPTO_SPOT = "crypto_spot"
    CRYPTO_PERPETUAL = "crypto_perpetual"
    COMMODITY_FUTURE = "commodity_future"
    COMMODITY_ETF = "commodity_etf"
    COMMODITY_SPOT = "commodity_spot"


class QuoteCurrency(str, Enum):
    TRY = "TRY"
    USD = "USD"
    USDT = "USDT"
    EUR = "EUR"


@dataclass(frozen=True)
class InstrumentMetadata:
    """Bolum 4'te zorunlu kilinan 19 alanli coklu piyasa enstruman metadata sozlesmesi."""

    instrument_id: str              # Benzersiz kimlik, orn. "BIST:THYAO:EQUITY", "BINANCE:BTCUSDT:PERP"
    symbol: str                     # Kanonik sembol, orn. "THYAO", "AAPL", "BTC/USDT"
    provider_symbol: str            # Saglayici sembolu (test fixture veya adaptör eslesmesi)
    asset_class: AssetClass
    instrument_type: InstrumentType
    exchange: str                   # Orn. "BIST", "NASDAQ", "BINANCE", "CME", "NYMEX"
    quote_currency: QuoteCurrency
    exchange_timezone: str          # IANA TZ: "Europe/Istanbul", "America/New_York", "UTC"
    calendar_id: str                # Takvim kimligi: "BIST_EQUITY", "US_EQUITY", "CRYPTO_24_7", "CME_COMMODITY"
    tick_size: float
    lot_size: float
    minimum_quantity: float
    contract_multiplier: float
    shortable: bool
    has_funding: bool
    trading_session: str            # Orn. "RTH", "CONTINUOUS_24_7", "CME_GLOBEX"
    benchmark_id: str               # Orn. "XU030", "SPX", "BTC", "DXY"
    sector: str
    active: bool = True
    is_fixture: bool = False        # Test fixture verisini uretim kuralindan acikca ayirir
    provider: str = ""              # Opsiyonel veri saglayici kimligi (TD-020 coklu saglayici)

    def __post_init__(self) -> None:
        if not self.instrument_id or ":" not in self.instrument_id:
            raise ConfigError(f"instrument_id 'EXCHANGE:SYMBOL:TYPE' biciminde olmali: {self.instrument_id!r}")
        if self.tick_size <= 0 or self.lot_size <= 0 or self.minimum_quantity <= 0 or self.contract_multiplier <= 0:
            raise ConfigError(f"enstruman sayisal kurallari pozitif olmali: {self.instrument_id}")
        # Varlik sinifi <-> urun turu tutarlilik kontrolu
        valid_map = {
            AssetClass.EQUITY: {InstrumentType.BIST_EQUITY, InstrumentType.US_EQUITY},
            AssetClass.CRYPTO: {InstrumentType.CRYPTO_SPOT, InstrumentType.CRYPTO_PERPETUAL},
            AssetClass.COMMODITY: {InstrumentType.COMMODITY_FUTURE, InstrumentType.COMMODITY_ETF, InstrumentType.COMMODITY_SPOT},
        }
        if self.instrument_type not in valid_map[self.asset_class]:
            raise ConfigError(
                f"asset_class={self.asset_class.value} ile instrument_type={self.instrument_type.value} uyumsuz"
            )
        # Spot / hisse urunlerinde funding olamaz
        if self.instrument_type in (
            InstrumentType.BIST_EQUITY,
            InstrumentType.US_EQUITY,
            InstrumentType.CRYPTO_SPOT,
            InstrumentType.COMMODITY_ETF,
            InstrumentType.COMMODITY_SPOT,
        ) and self.has_funding:
            raise ConfigError(f"{self.instrument_type.value} urununde has_funding=True olamaz")


@dataclass(frozen=True)
class IndexMembership:
    """Tarihsel endeks uyeligi (hayatta kalma yanliligini onlemek icin baslangic/bitis tarihli)."""

    instrument_id: str
    index_id: str                   # Orn. "BIST30", "US_LARGE_30", "CRYPTO_30", "COMMODITY_7"
    start_date: date
    end_date: date | None = None    # None => halen uye

    def __post_init__(self) -> None:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ConfigError(f"end_date ({self.end_date}) < start_date ({self.start_date})")

    def is_member_on(self, d: date) -> bool:
        if d < self.start_date:
            return False
        if self.end_date is not None and d > self.end_date:
            return False
        return True


@dataclass(frozen=True)
class UniverseCapacitySpec:
    """Bolum 5 hedef kapasite tanimi (kesin sembol listesi henuz dondurulmadan)."""

    bist_30: int = 30
    us_30: int = 30
    crypto_30: int = 30
    commodity_7: int = 7

    @property
    def commodities(self) -> int:
        return self.commodity_7

    @property
    def total_target(self) -> int:
        return self.bist_30 + self.us_30 + self.crypto_30 + self.commodity_7


@dataclass(frozen=True)
class UniverseSpec:
    """Saglayicidan bagimsiz coklu piyasa evren sozlesmesi (schema='universe/2')."""

    schema: str = "universe/2"
    capacity: UniverseCapacitySpec = field(default_factory=UniverseCapacitySpec)
    instruments: tuple[InstrumentMetadata, ...] = ()
    memberships: tuple[IndexMembership, ...] = ()
    is_fixture: bool = False

    def __post_init__(self) -> None:
        ids = [i.instrument_id for i in self.instruments]
        if len(set(ids)) != len(ids):
            raise ConfigError("UniverseSpec yinelenen instrument_id iceriyor")

    def by_id(self) -> Mapping[str, InstrumentMetadata]:
        return {i.instrument_id: i for i in self.instruments}

    def members_of(self, index_id: str, on_date: date) -> list[InstrumentMetadata]:
        lookup = self.by_id()
        out = []
        for m in self.memberships:
            if m.index_id == index_id and m.is_member_on(on_date) and m.instrument_id in lookup:
                inst = lookup[m.instrument_id]
                if inst.active:
                    out.append(inst)
        return out


def to_legacy_symbol_rules(meta: InstrumentMetadata, *, min_notional: float = 0.0, max_qty: float = 1e9) -> SymbolRules:
    """Geriye uyumluluk koprusu: InstrumentMetadata -> mevcut SymbolRules (eski motor/broker kodu icin)."""
    return SymbolRules(
        pair=meta.symbol if "/" in meta.symbol else f"{meta.symbol}/{meta.quote_currency.value}",
        symbol=meta.provider_symbol,
        tick=meta.tick_size,
        step=meta.lot_size,
        min_qty=meta.minimum_quantity,
        max_qty=max_qty,
        min_notional=min_notional,
    )


def build_test_fixture_universe() -> UniverseSpec:
    """Bolum 5'te belirtilen 8 test fixture enstrumani (URETIM YAPILANDIRMASI DEGILDIR)."""
    insts = (
        InstrumentMetadata(
            instrument_id="BIST:THYAO:EQUITY",
            symbol="THYAO",
            provider_symbol="FIXTURE_THYAO.IS",
            asset_class=AssetClass.EQUITY,
            instrument_type=InstrumentType.BIST_EQUITY,
            exchange="BIST",
            quote_currency=QuoteCurrency.TRY,
            exchange_timezone="Europe/Istanbul",
            calendar_id="BIST_EQUITY_FIXTURE",
            tick_size=0.05,
            lot_size=1.0,
            minimum_quantity=1.0,
            contract_multiplier=1.0,
            shortable=False,
            has_funding=False,
            trading_session="BIST_CONTINUOUS",
            benchmark_id="XU030",
            sector="Transportation",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="BIST:ASELS:EQUITY",
            symbol="ASELS",
            provider_symbol="FIXTURE_ASELS.IS",
            asset_class=AssetClass.EQUITY,
            instrument_type=InstrumentType.BIST_EQUITY,
            exchange="BIST",
            quote_currency=QuoteCurrency.TRY,
            exchange_timezone="Europe/Istanbul",
            calendar_id="BIST_EQUITY_FIXTURE",
            tick_size=0.02,
            lot_size=1.0,
            minimum_quantity=1.0,
            contract_multiplier=1.0,
            shortable=False,
            has_funding=False,
            trading_session="BIST_CONTINUOUS",
            benchmark_id="XU030",
            sector="Defense",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="NASDAQ:AAPL:EQUITY",
            symbol="AAPL",
            provider_symbol="FIXTURE_AAPL",
            asset_class=AssetClass.EQUITY,
            instrument_type=InstrumentType.US_EQUITY,
            exchange="NASDAQ",
            quote_currency=QuoteCurrency.USD,
            exchange_timezone="America/New_York",
            calendar_id="US_EQUITY_FIXTURE",
            tick_size=0.01,
            lot_size=1.0,
            minimum_quantity=1.0,
            contract_multiplier=1.0,
            shortable=False,
            has_funding=False,
            trading_session="US_RTH",
            benchmark_id="SPX",
            sector="Technology",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="NASDAQ:NVDA:EQUITY",
            symbol="NVDA",
            provider_symbol="FIXTURE_NVDA",
            asset_class=AssetClass.EQUITY,
            instrument_type=InstrumentType.US_EQUITY,
            exchange="NASDAQ",
            quote_currency=QuoteCurrency.USD,
            exchange_timezone="America/New_York",
            calendar_id="US_EQUITY_FIXTURE",
            tick_size=0.01,
            lot_size=1.0,
            minimum_quantity=1.0,
            contract_multiplier=1.0,
            shortable=False,
            has_funding=False,
            trading_session="US_RTH",
            benchmark_id="SPX",
            sector="Semiconductors",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="BINANCE:BTCUSDT:PERP",
            symbol="BTC/USDT",
            provider_symbol="BTCUSDT",
            asset_class=AssetClass.CRYPTO,
            instrument_type=InstrumentType.CRYPTO_PERPETUAL,
            exchange="BINANCE",
            quote_currency=QuoteCurrency.USDT,
            exchange_timezone="UTC",
            calendar_id="CRYPTO_24_7",
            tick_size=0.1,
            lot_size=0.001,
            minimum_quantity=0.001,
            contract_multiplier=1.0,
            shortable=True,
            has_funding=True,
            trading_session="CONTINUOUS_24_7",
            benchmark_id="BTC",
            sector="Crypto_L1",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="BINANCE:ETHUSDT:SPOT",
            symbol="ETH/USDT",
            provider_symbol="ETHUSDT",
            asset_class=AssetClass.CRYPTO,
            instrument_type=InstrumentType.CRYPTO_SPOT,
            exchange="BINANCE",
            quote_currency=QuoteCurrency.USDT,
            exchange_timezone="UTC",
            calendar_id="CRYPTO_24_7",
            tick_size=0.01,
            lot_size=0.0001,
            minimum_quantity=0.0001,
            contract_multiplier=1.0,
            shortable=False,
            has_funding=False,
            trading_session="CONTINUOUS_24_7",
            benchmark_id="BTC",
            sector="Crypto_L1",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="CME:GC_FIXTURE:FUTURE",
            symbol="GC_FIXTURE",
            provider_symbol="FIXTURE_GC",
            asset_class=AssetClass.COMMODITY,
            instrument_type=InstrumentType.COMMODITY_FUTURE,
            exchange="CME",
            quote_currency=QuoteCurrency.USD,
            exchange_timezone="America/New_York",
            calendar_id="CME_COMMODITY_FIXTURE",
            tick_size=0.1,
            lot_size=1.0,
            minimum_quantity=1.0,
            contract_multiplier=100.0,
            shortable=True,
            has_funding=False,
            trading_session="CME_GLOBEX",
            benchmark_id="GOLD",
            sector="Precious_Metals",
            active=True,
            is_fixture=True,
        ),
        InstrumentMetadata(
            instrument_id="NYMEX:CL_FIXTURE:FUTURE",
            symbol="CL_FIXTURE",
            provider_symbol="FIXTURE_CL",
            asset_class=AssetClass.COMMODITY,
            instrument_type=InstrumentType.COMMODITY_FUTURE,
            exchange="NYMEX",
            quote_currency=QuoteCurrency.USD,
            exchange_timezone="America/New_York",
            calendar_id="CME_COMMODITY_FIXTURE",
            tick_size=0.01,
            lot_size=1.0,
            minimum_quantity=1.0,
            contract_multiplier=1000.0,
            shortable=True,
            has_funding=False,
            trading_session="CME_GLOBEX",
            benchmark_id="CRUDE_OIL",
            sector="Energy",
            active=True,
            is_fixture=True,
        ),
    )
    memberships = (
        IndexMembership("BIST:THYAO:EQUITY", "BIST30", date(2020, 1, 1), None),
        IndexMembership("BIST:ASELS:EQUITY", "BIST30", date(2020, 1, 1), None),
        IndexMembership("NASDAQ:AAPL:EQUITY", "US_30", date(2020, 1, 1), None),
        IndexMembership("NASDAQ:NVDA:EQUITY", "US_30", date(2020, 1, 1), None),
        IndexMembership("BINANCE:BTCUSDT:PERP", "CRYPTO_30", date(2020, 1, 1), None),
        IndexMembership("BINANCE:ETHUSDT:SPOT", "CRYPTO_30", date(2020, 1, 1), None),
        IndexMembership("CME:GC_FIXTURE:FUTURE", "COMMODITY_7", date(2020, 1, 1), None),
        IndexMembership("NYMEX:CL_FIXTURE:FUTURE", "COMMODITY_7", date(2020, 1, 1), None),
    )
    return UniverseSpec(
        schema="universe/2",
        capacity=UniverseCapacitySpec(),
        instruments=insts,
        memberships=memberships,
        is_fixture=True,
    )


def load_universe_config(path: str | Path, *, allow_fixture: bool = False) -> UniverseSpec:
    """Yapilandirilabilir enstruman evrenini JSON dosyasindan yukler (TD-014 uyumlu).

    - allow_fixture=False (uretim varsayilani): is_fixture=True, SYN_* veya FIXTURE iceren
      enstrumanlar fail-closed ConfigError ile reddedilir.
    - Bos instruments listesi gecerlidir (proje sahibi listeyi doldurana kadar 0 enstruman).
    """
    p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError(f"evren dosyasi okunamadi ({p}): {exc}") from exc
    if not isinstance(raw, dict) or raw.get("schema") != "universe/2":
        raise ConfigError(f"desteklenmeyen evren semasi: {raw.get('schema')!r}")
    is_fix_u = bool(raw.get("is_fixture", False))
    if is_fix_u and not allow_fixture:
        raise ConfigError("TD-014 ihlali: is_fixture=True evren uretimde kullanilamaz")

    cap_raw = raw.get("capacity") or {}
    cap = UniverseCapacitySpec(
        bist_30=int(cap_raw.get("bist", cap_raw.get("bist_30", 30))),
        us_30=int(cap_raw.get("us", cap_raw.get("us_30", 30))),
        crypto_30=int(cap_raw.get("crypto", cap_raw.get("crypto_30", 30))),
        commodity_7=int(cap_raw.get("commodities", cap_raw.get("commodity_9", cap_raw.get("commodity_7", 7)))),
    )

    insts: list[InstrumentMetadata] = []
    for item in raw.get("instruments", ()):
        if not isinstance(item, Mapping):
            raise ConfigError("enstruman kaydi nesne (dict) olmali")
        inst = InstrumentMetadata(
            instrument_id=str(item["instrument_id"]),
            symbol=str(item["symbol"]),
            provider_symbol=str(item["provider_symbol"]),
            asset_class=AssetClass(str(item["asset_class"])),
            instrument_type=InstrumentType(str(item["instrument_type"])),
            exchange=str(item["exchange"]),
            quote_currency=QuoteCurrency(str(item["quote_currency"])),
            exchange_timezone=str(item["exchange_timezone"]),
            calendar_id=str(item["calendar_id"]),
            tick_size=float(item["tick_size"]),
            lot_size=float(item["lot_size"]),
            minimum_quantity=float(item["minimum_quantity"]),
            contract_multiplier=float(item.get("contract_multiplier", 1.0)),
            shortable=bool(item.get("shortable", False)),
            has_funding=bool(item.get("has_funding", False)),
            trading_session=str(item["trading_session"]),
            benchmark_id=str(item["benchmark_id"]),
            sector=str(item["sector"]),
            active=bool(item.get("active", True)),
            is_fixture=bool(item.get("is_fixture", False)),
            provider=str(item.get("provider", "")),
        )
        if not allow_fixture:
            upper_tokens = (
                inst.instrument_id.upper(),
                inst.symbol.upper(),
                inst.provider_symbol.upper(),
                inst.calendar_id.upper(),
            )
            if inst.is_fixture or any(t.startswith("SYN_") or "FIXTURE" in t for t in upper_tokens):
                raise ConfigError(
                    f"TD-014 ihlali: sentetik/fixture enstruman uretim evrenine eklenemez: {inst.instrument_id}"
                )
        insts.append(inst)

    mems: list[IndexMembership] = []
    for m in raw.get("memberships", ()):
        mems.append(
            IndexMembership(
                instrument_id=str(m["instrument_id"]),
                index_id=str(m["index_id"]),
                start_date=date.fromisoformat(str(m["start_date"])),
                end_date=(date.fromisoformat(str(m["end_date"])) if m.get("end_date") else None),
            )
        )

    return UniverseSpec(
        schema="universe/2",
        capacity=cap,
        instruments=tuple(insts),
        memberships=tuple(mems),
        is_fixture=is_fix_u,
    )
