"""Motor hata sinifleri (02 §3)."""


class EngineError(Exception):
    """Taban."""


class ConfigError(EngineError, ValueError):
    pass


class ClockError(EngineError):
    pass


class DataError(EngineError):
    pass


class StateError(EngineError):
    pass


class BrokerError(EngineError):
    pass


class BrokerUncertain(BrokerError):
    pass


class FailClosed(EngineError):
    pass


class EngineExit(Exception):
    """Surec cikisi (systemd yeniden baslatir). `code` cikis kodu. errors.py'de durur ki brokers/ (engine'i iceri alamaz)
    ayni sinifi firlatabilsin; engine.EngineExit ayni nesnedir."""

    def __init__(self, code: int, message: str = "") -> None:
        super().__init__(message or f"exit {code}")
        self.code = code


# ---------------------------------------------------------------------------------------------------------------------
# Hata siniflandirma: KOD hatasi (programlama) - GECICI hata (ag/veri/borsa). 1L3A motor/canli/paper_veri.py'den uyarlandi.
# Programlama hatalari gecici sayilip gizlenmez; gecici hatalar kod hatasi sayilip kol atlama/durus tetiklemez. Tek yer: tur
# koruyucusu (tur_koruyucu.py) ve sinyal kaynagi (kol kod hatasi yalitimi: yakala, logla, say, o kolu bu tur atla) bu iki yardimciyi kullanir.
import json as _json

CODE_ERRORS: tuple[type[BaseException], ...] = (
    TypeError, AttributeError, KeyError, IndexError, NameError, ImportError, AssertionError, NotImplementedError,
    ZeroDivisionError, ArithmeticError)

# Motorun kendi hiyerarsisi (DataError, BrokerError, ClockError, ConfigError...) ve ag/ayrisitirma hatalari GECICI/veri
# kaynaklidir. ConfigError bir ValueError'dur; EngineError oldugu icin burada gecici sayilir (kod hatasi degil).
TRANSIENT_ERRORS: tuple[type[BaseException], ...] = (EngineError, OSError, _json.JSONDecodeError, UnicodeError)

# Strateji KARAR kodunda ayrica ValueError de kod hatasidir (1L3A karari): o kol bu tur atlanir, tur surer. Veri cekme /
# yeniden deneme yolunda ValueError gecici kalir (`is_code_error` degismez).
STRATEGY_CODE_ERRORS: tuple[type[BaseException], ...] = CODE_ERRORS + (ValueError,)


def _is_transient(e: BaseException) -> bool:
    if isinstance(e, TRANSIENT_ERRORS):
        return True
    # borsa istemcisi hatalari (marketdata.rest_public.ExchangeError ve altlari): errors.py yaprak kalir, ad ile taninir
    return any(c.__name__ == "ExchangeError" for c in type(e).__mro__)


def is_code_error(e: BaseException) -> bool:
    """Programlama hatasi mi (TypeError, KeyError, ZeroDivisionError...)? Ag/veri/borsa hatalari asla (ValueError dahil degil)."""
    return isinstance(e, CODE_ERRORS) and not _is_transient(e)


def is_strategy_error(e: BaseException) -> bool:
    """Strateji karar kodundaki hata atlanmasi gerekir mi: kod hatasi + ValueError; gecici hatalar HARIC."""
    return isinstance(e, STRATEGY_CODE_ERRORS) and not _is_transient(e)


# --- FAZ A: Gercek/testnet emir kilidi (yaprak modul; config.py ve execution_guard.py tarafindan paylasilir) ---
SUPPORTED_MODES: tuple[str, ...] = ("backtest", "paper", "signal_only", "research")
BLOCKED_LIVE_MODES: tuple[str, ...] = ("live", "testnet")
_LIVE_ENV_TRIGGERS: tuple[str, ...] = ("TRADER_MODE", "TRADER_ENV", "ENGINE_MODE")
_LIVE_FLAG_TRIGGERS: tuple[str, ...] = ("LIVE_CONFIRM", "TRADER_ALLOW_LIVE")


class LiveExecutionDisabledError(ConfigError):
    """Gercek veya testnet emir gonderimi, canli broker veya canli anahtar okuma girisimi engellendi."""

    code = "live_execution_disabled"


def assert_supported_mode(mode: str, *, context: str = "") -> str:
    """Calisma biciminin desteklenen 4 moddan biri oldugunu dogrular; live/testnet icin acik hata firlatir."""
    if not isinstance(mode, str):
        raise ConfigError(f"gecersiz calisma bicimi tipi: {mode!r}")
    m = mode.strip().lower()
    if m in BLOCKED_LIVE_MODES:
        prefix = f"[{context}] " if context else ""
        raise LiveExecutionDisabledError(
            f"{prefix}gercek/testnet emir gonderimi kapatildi (mode={mode!r}); "
            f"izinli modlar: {', '.join(SUPPORTED_MODES)}"
        )
    if m not in SUPPORTED_MODES:
        raise ConfigError(
            f"desteklenmeyen calisma bicimi: {mode!r} (izinli: {', '.join(SUPPORTED_MODES)})"
        )
    return m


def assert_no_live_env_override(env, *, context: str = "") -> None:
    """Ortam degiskenleri uzerinden canli/testnet modunun acilmasini engeller."""
    if not env:
        return
    for key in _LIVE_ENV_TRIGGERS:
        val = env.get(key)
        if val and str(val).strip().lower() in BLOCKED_LIVE_MODES:
            prefix = f"[{context}] " if context else ""
            raise LiveExecutionDisabledError(
                f"{prefix}ortam degiskeni {key}={val!r} ile gercek/testnet emir modu acilamaz"
            )
    for key in _LIVE_FLAG_TRIGGERS:
        val = env.get(key)
        if val is not None and str(val).strip().lower() not in ("", "0", "false", "no", "off"):
            prefix = f"[{context}] " if context else ""
            raise LiveExecutionDisabledError(
                f"{prefix}ortam degiskeni {key}={val!r} ile canli onay/emir modu acilamaz"
            )


def assert_non_live_broker(broker, *, context: str = "") -> None:
    """Broker orneginin veya sinifinin canli/testnet emir broker'i olmadigini dogrular."""
    if broker is None:
        return
    cls_name = broker.__name__ if isinstance(broker, type) else type(broker).__name__
    mod_name = getattr(broker if isinstance(broker, type) else type(broker), "__module__", "")
    is_live_cls = (
        cls_name in ("BinanceFuturesBroker", "LiveBroker")
        or "binance_futures" in mod_name
        or bool(getattr(broker, "_is_live_broker", False))
    )
    if is_live_cls:
        prefix = f"[{context}] " if context else ""
        raise LiveExecutionDisabledError(
            f"{prefix}canli/testnet broker kullanimi engellendi: {cls_name}"
        )


def block_live_entrypoint(name: str) -> None:
    """Canli/testnet yardimci scriptlerinin veya REST emir uclarinin calistirilmasini aninda durdurur."""
    raise LiveExecutionDisabledError(
        f"[{name}] gercek/testnet emir ve canli baglanti giris noktasi FAZ A ile kapatildi; "
        f"API anahtari okunmaz ve ag baglantisi kurulmaz."
    )
