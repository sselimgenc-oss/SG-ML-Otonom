"""FAZ B Bolum 11: PaperBroker coklu piyasa sanal icra profilleri, gercekci gap-stop dolumu
ve para birimi izolasyonu (TRY / USD / USDT).

Desteklenen profiller:
  - CASH_EQUITY      : funding=0, likidasyon yok, kaldirac 1x, short yalniz shortable=True ise
  - CRYPTO_SPOT      : funding=0, likidasyon yok, kaldirac 1x, short reddedilir
  - CRYPTO_PERPETUAL : mevcut PaperBroker perpetual davranisi aynen korunur
  - COMMODITY_FUTURE : kontrat carpani, tick degeri, vade/rollover zorunlu; eksikse acik hata
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any

from .errors import BrokerError, ConfigError
from .instruments import InstrumentMetadata, InstrumentType, QuoteCurrency


class ExecutionProfile(str, Enum):
    CASH_EQUITY = "CASH_EQUITY"
    CRYPTO_SPOT = "CRYPTO_SPOT"
    CRYPTO_PERPETUAL = "CRYPTO_PERPETUAL"
    COMMODITY_FUTURE = "COMMODITY_FUTURE"


class ShortNotSupportedError(BrokerError):
    """Desteklenmeyen short islemi reddedildi."""


class UnsupportedProfileError(BrokerError):
    """Henuz eksiksiz desteklenmeyen urun/kontrat profili — yanlis finansal sonuc uretilmez."""


class CurrencyMismatchError(BrokerError):
    """Farkli para birimlerinin (TRY/USD/USDT) FX donusumu olmadan karistirilmasi engellendi."""


@dataclass(frozen=True)
class CommodityContractSpec:
    """COMMODITY_FUTURE profili icin zorunlu kontrat gereksinimleri."""

    contract_multiplier: float
    tick_size: float
    tick_value: float
    expiry_date: date
    rollover_policy: str            # Orn. "front_to_next_5bd"


@dataclass(frozen=True)
class ProfilePolicy:
    profile: ExecutionProfile
    allow_funding: bool
    allow_liquidation: bool
    margin_multiplier_cap: float
    allow_short: bool
    contract_spec: CommodityContractSpec | None = None


def resolve_execution_profile(
    meta: InstrumentMetadata,
    *,
    commodity_spec: CommodityContractSpec | None = None,
) -> ProfilePolicy:
    """InstrumentMetadata'dan dogru sanal icra profilini belirler."""
    it = meta.instrument_type
    if it in (InstrumentType.BIST_EQUITY, InstrumentType.US_EQUITY):
        return ProfilePolicy(
            profile=ExecutionProfile.CASH_EQUITY,
            allow_funding=False,
            allow_liquidation=False,
            margin_multiplier_cap=1.0,
            allow_short=bool(meta.shortable),
        )
    if it == InstrumentType.CRYPTO_SPOT:
        return ProfilePolicy(
            profile=ExecutionProfile.CRYPTO_SPOT,
            allow_funding=False,
            allow_liquidation=False,
            margin_multiplier_cap=1.0,
            allow_short=False,
        )
    if it in (InstrumentType.COMMODITY_ETF, InstrumentType.COMMODITY_SPOT):
        return ProfilePolicy(
            profile=ExecutionProfile.CRYPTO_SPOT,
            allow_funding=False,
            allow_liquidation=False,
            margin_multiplier_cap=1.0,
            allow_short=bool(meta.shortable),
        )
    if it == InstrumentType.CRYPTO_PERPETUAL:
        return ProfilePolicy(
            profile=ExecutionProfile.CRYPTO_PERPETUAL,
            allow_funding=True,
            allow_liquidation=True,
            margin_multiplier_cap=10.0,
            allow_short=True,
        )
    if it == InstrumentType.COMMODITY_FUTURE:
        if commodity_spec is None:
            raise UnsupportedProfileError(
                f"COMMODITY_FUTURE ({meta.instrument_id}) icin kontrat carpani, tick degeri, vade ve "
                f"rollover spesifikasyonu zorunludur; eksik spesifikasyonla yanlis finansal sonuc uretilmez"
            )
        if commodity_spec.contract_multiplier <= 0 or commodity_spec.tick_value <= 0:
            raise UnsupportedProfileError("COMMODITY_FUTURE kontrat carpani ve tick_value pozitif olmali")
        return ProfilePolicy(
            profile=ExecutionProfile.COMMODITY_FUTURE,
            allow_funding=False,
            allow_liquidation=True,
            margin_multiplier_cap=5.0,
            allow_short=True,
            contract_spec=commodity_spec,
        )
    raise UnsupportedProfileError(f"desteklenmeyen urun tipi: {it!r}")


def compute_gap_aware_stop_fill(
    *,
    side: str,
    stop_price: float,
    bar_open: float,
    bar_high: float,
    bar_low: float,
    slip_bps: float = 0.0,
) -> tuple[bool, float, bool]:
    """Bolum 11: Gap durumunda stop seviyesinden kusursuz dolum uydurmaz!

    Donus: (triggered, fill_price, was_gapped)
    - Long stop: bar_open <= stop_price ise gap-through olmustur -> gercek dolum bar_open'dan (ve kayma ile daha kotu).
    - Short stop: bar_open >= stop_price ise gap-through olmustur -> gercek dolum bar_open'dan (ve kayma ile daha kotu).
    """
    slip = abs(float(slip_bps)) / 10_000.0
    if side == "long":
        if bar_open <= stop_price:
            return True, round(bar_open * (1.0 - slip), 8), True
        if bar_low <= stop_price:
            return True, round(stop_price * (1.0 - slip), 8), False
        return False, 0.0, False
    if side == "short":
        if bar_open >= stop_price:
            return True, round(bar_open * (1.0 + slip), 8), True
        if bar_high >= stop_price:
            return True, round(stop_price * (1.0 + slip), 8), False
        return False, 0.0, False
    raise ConfigError(f"gecersiz side: {side!r}")


@dataclass
class CurrencyWallet:
    currency: QuoteCurrency
    initial_balance: float
    balance: float
    realized_pnl: float = 0.0
    total_fees: float = 0.0
    total_funding: float = 0.0
    closed_trades: int = 0


class MultiCurrencyWalletBook:
    """TRY, USD ve USDT kasalarini kesin olarak izole eden sanal muhasebe defteri.

    - Farkli para birimleri asla birbirine karistirilmaz.
    - FX donusum verisi olmadan birlesik portfoy getirisi hesaplanmaz.
    """

    def __init__(self, initial_balances: dict[QuoteCurrency, float]) -> None:
        if not initial_balances:
            raise ConfigError("en az bir para birimi kasasi tanimlanmali")
        self._wallets: dict[QuoteCurrency, CurrencyWallet] = {}
        for cur, amt in initial_balances.items():
            if amt <= 0:
                raise ConfigError(f"{cur.value} baslangic bakiyesi pozitif olmali")
            self._wallets[cur] = CurrencyWallet(currency=cur, initial_balance=float(amt), balance=float(amt))

    def wallet(self, currency: QuoteCurrency) -> CurrencyWallet:
        if currency not in self._wallets:
            raise CurrencyMismatchError(f"tanimli kasa yok: {currency.value}")
        return self._wallets[currency]

    def apply_trade_settlement(
        self,
        *,
        meta: InstrumentMetadata,
        policy: ProfilePolicy,
        side: str,
        qty: float,
        entry_price: float,
        exit_price: float,
        fee: float = 0.0,
        funding: float = 0.0,
        leverage: float = 1.0,
    ) -> dict[str, Any]:
        """Profil kurallarini uygulayarak ilgili para birimi kasasina net PnL isler."""
        if side == "short" and not policy.allow_short:
            raise ShortNotSupportedError(
                f"{policy.profile.value} profilinde ({meta.instrument_id}) short islemi desteklenmiyor"
            )
        if leverage > policy.margin_multiplier_cap + 1e-9:
            raise BrokerError(
                f"{policy.profile.value} profilinde kaldirac={leverage} > tavan={policy.margin_multiplier_cap}"
            )
        if not policy.allow_funding and abs(funding) > 1e-12:
            raise BrokerError(
                f"{policy.profile.value} profilinde ({meta.instrument_id}) funding uygulanamaz"
            )
        if policy.profile == ExecutionProfile.COMMODITY_FUTURE and policy.contract_spec is None:
            raise UnsupportedProfileError("COMMODITY_FUTURE kontrat spesifikasyonu eksik")

        w = self.wallet(meta.quote_currency)
        mult = policy.contract_spec.contract_multiplier if policy.contract_spec else meta.contract_multiplier
        direction = 1.0 if side == "long" else -1.0
        gross = direction * (exit_price - entry_price) * qty * mult
        eff_funding = funding if policy.allow_funding else 0.0
        net = gross - abs(fee) - eff_funding

        w.balance = round(w.balance + net, 6)
        w.realized_pnl = round(w.realized_pnl + net, 6)
        w.total_fees = round(w.total_fees + abs(fee), 6)
        w.total_funding = round(w.total_funding + eff_funding, 6)
        w.closed_trades += 1
        return {
            "currency": meta.quote_currency.value,
            "profile": policy.profile.value,
            "gross_pnl": round(gross, 6),
            "fee": round(abs(fee), 6),
            "funding": round(eff_funding, 6),
            "net_pnl": round(net, 6),
            "wallet_balance": w.balance,
        }

    def combined_return_pct(
        self,
        *,
        base_currency: QuoteCurrency,
        fx_rates_to_base: dict[QuoteCurrency, float] | None = None,
    ) -> float:
        """FX donusum verisi olmadan coklu para birimli birlesik getiri hesaplamayi reddeder."""
        if len(self._wallets) == 1 and base_currency in self._wallets:
            w = self._wallets[base_currency]
            return round((w.balance - w.initial_balance) / w.initial_balance * 100.0, 4)

        if not fx_rates_to_base:
            raise CurrencyMismatchError(
                "FX donusum verisi olmadan TRY/USD/USDT birlesik portfoy getirisi hesaplanamaz"
            )
        init_total = 0.0
        cur_total = 0.0
        for cur, w in self._wallets.items():
            rate = 1.0 if cur == base_currency else fx_rates_to_base.get(cur)
            if rate is None or rate <= 0:
                raise CurrencyMismatchError(f"{cur.value} -> {base_currency.value} FX kuru eksik veya gecersiz")
            init_total += w.initial_balance * rate
            cur_total += w.balance * rate
        return round((cur_total - init_total) / init_total * 100.0, 4)
