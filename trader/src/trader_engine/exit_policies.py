"""Motor ornegine ozel, dogrulanmis ve salt-okunur cikis politikasi altyapisi (FAZ 1 / GOREV 004B-1).

Bu modul surec-geneli mutable bir kayit (global registry) OLUSTURMAZ ve
`position_manager._EXIT_REGISTRY` sozlugune bagimli DEGILDIR. Her Engine ornegi
kendi salt-okunur `ExitPolicyResolver` ornegini tasir.
"""
from __future__ import annotations

import inspect
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

_UNSET = object()


def resolve_policy_provider(
    strategy: object,
    *,
    strategy_name: str | None = None,
) -> tuple[bool, object]:
    """Stratejide `default_exit_policies` niteliginin tanimli olup olmadigini ayirt eder.

    `inspect.getattr_static` ile niteligin gercekten yok olmasi ile `@property` /
    tanimlayici icinden firlatilan `AttributeError` arasindaki fark korunur;
    tanimlayici icindeki hatalar `ExitPolicyError('policy_provider_error')` olarak
    orijinal `__cause__` korunarak yukseltilir. `KeyboardInterrupt` ve `SystemExit`
    gibi `BaseException` istisnalari yutulmaz.
    """
    try:
        inspect.getattr_static(strategy, "default_exit_policies")
    except AttributeError:
        return (False, None)
    try:
        provider = getattr(strategy, "default_exit_policies")
    except ExitPolicyError:
        raise
    except Exception as exc:
        raise ExitPolicyError(
            "policy_provider_error",
            f"{strategy_name!r} stratejisinde default_exit_policies erisimi basarisiz: "
            f"{type(exc).__name__}: {exc}",
        ) from exc
    return (provider is not None, provider)

ExitMode = Literal["target", "trail"]
VALID_EXIT_MODES: tuple[ExitMode, ...] = ("target", "trail")


class ExitPolicyError(ValueError):
    """Cikis politikasi tanim, dogrulama veya kapsam hatasi; `code` makine tarafindan okunur."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


# GOREV 003 ledger.py kurulum kodu sozlesmesiyle birebir hizali (2..19 karakter, eski + alt cizgili):
#   - Eski bicim: ASCII buyuk harfle baslar, 2..8 alfanumerik ana kod, istege bagli '-' + 2..10 alfanumerik
#   - Yeni bicim: toplam 2..19 karakter, ASCII buyuk harfle baslar, yalniz [A-Z0-9_], en az bir '_',
#     basta/sonda/art arda '_' yok, '-' ve '_' birlikte yok. Kol anahtarlari (orn. BEAR_TRAP@1h) reddedilir.
_SETUP_RE = re.compile(
    r"\A(?:[A-Z][A-Z0-9]{1,7}(?:-[A-Z0-9]{2,10})?|(?=[A-Z0-9_]{2,19}\Z)[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\Z"
)


def _validate_setup_name(setup: object) -> str:
    if not isinstance(setup, str) or _SETUP_RE.fullmatch(setup) is None:
        raise ExitPolicyError("invalid_setup_name", f"gecersiz setup adi: {setup!r}")
    return setup


@dataclass(frozen=True)
class ExitPolicySpec:
    """Tek bir setup icin degistirilemez cikis politikasi tanimi.

    - `mode`: 'target' veya 'trail'
    - `time_stop_bars`: pozitif tamsayi (>= 1) veya zaman stopunun acikca kapali oldugunu
      gosteren `None`.
    - Mevcut sozlesme geregi `mode == 'trail'` iken zaman stopu kullanilmaz (`time_stop_bars`
      yalnizca `None` olabilir).
    """

    mode: ExitMode
    time_stop_bars: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.mode, str) or self.mode not in VALID_EXIT_MODES:
            raise ExitPolicyError(
                "invalid_exit_mode",
                f"cikis modu gecersiz: {self.mode!r} (izinli: {VALID_EXIT_MODES})",
            )
        ts = self.time_stop_bars
        if ts is not None:
            if isinstance(ts, bool) or not isinstance(ts, int):
                raise ExitPolicyError(
                    "invalid_time_stop_type",
                    f"time_stop_bars pozitif tamsayi veya None olmali, gelen: {ts!r} ({type(ts).__name__})",
                )
            if ts < 1:
                raise ExitPolicyError(
                    "invalid_time_stop_value",
                    f"time_stop_bars >= 1 veya None olmali, gelen: {ts!r}",
                )
            if self.mode == "trail":
                raise ExitPolicyError(
                    "trail_time_stop_not_allowed",
                    f"trail kipinde zaman stopu tanimlanamaz (time_stop_bars={ts!r}); None olmali",
                )


def _normalize_entries(
    policies: Mapping[str, ExitPolicySpec] | Iterable[tuple[str, ExitPolicySpec]],
) -> dict[str, ExitPolicySpec]:
    """Politika girdilerini dogrular, savunmaci kopya alir ve yinelenen/celisen anahtarlari reddeder."""
    items: Iterable[tuple[object, object]]
    if isinstance(policies, Mapping):
        items = policies.items()
    elif isinstance(policies, (str, bytes)) or not isinstance(policies, Iterable):
        raise ExitPolicyError(
            "invalid_policy_collection",
            f"cikis politikalari Mapping veya (setup, ExitPolicySpec) dizisi olmali, gelen: {type(policies).__name__}",
        )
    else:
        items = policies

    out: dict[str, ExitPolicySpec] = {}
    for raw_pair in items:
        if not isinstance(raw_pair, tuple) or len(raw_pair) != 2:
            raise ExitPolicyError(
                "invalid_policy_entry",
                f"politika girdisi (setup, ExitPolicySpec) ikilisi olmali: {raw_pair!r}",
            )
        raw_setup, spec = raw_pair
        setup = _validate_setup_name(raw_setup)
        if not isinstance(spec, ExitPolicySpec):
            raise ExitPolicyError(
                "invalid_policy_spec",
                f"{setup!r} icin ExitPolicySpec bekleniyor, gelen: {type(spec).__name__}",
            )
        if setup in out:
            prev = out[setup]
            if prev != spec:
                raise ExitPolicyError(
                    "conflicting_setup_policy",
                    f"{setup!r} icin celisen cikis politikasi: onceki={prev!r}, yeni={spec!r}",
                )
            raise ExitPolicyError(
                "duplicate_setup_policy",
                f"{setup!r} icin yinelenen cikis politikasi tanimi",
            )
        out[setup] = spec
    return out


@dataclass(frozen=True)
class ExitPolicyResolver:
    """Motor ornegine ozel, salt-okunur ve bagimsiz cikis politikasi cozumleyicisi.

    Tanimsiz setup ile tanimli fakat zaman stopu kapali (`time_stop_bars=None`) setup
    acikca ayrilir:
      - `has("DARVAS_BRK") -> True`, `get("DARVAS_BRK") -> ExitPolicySpec("target", None)`,
        `mode_of("DARVAS_BRK") -> "target"`, `time_stop_of("DARVAS_BRK") -> None`
      - `has("UNKNOWN") -> False`, `get("UNKNOWN") -> None`, `mode_of("UNKNOWN") -> None`,
        `require("UNKNOWN") -> ExitPolicyError`, `time_stop_of("UNKNOWN") -> ExitPolicyError`
    """

    specs: Mapping[str, ExitPolicySpec]
    strategy_name: str | None = None
    strategy_version: str | None = None

    def __post_init__(self) -> None:
        normalized = _normalize_entries(self.specs)
        object.__setattr__(self, "specs", MappingProxyType(normalized))
        if self.strategy_name is not None and (not isinstance(self.strategy_name, str) or not self.strategy_name):
            raise ExitPolicyError("invalid_strategy_name", f"gecersiz strategy_name: {self.strategy_name!r}")
        if self.strategy_version is not None and (not isinstance(self.strategy_version, str) or not self.strategy_version):
            raise ExitPolicyError("invalid_strategy_version", f"gecersiz strategy_version: {self.strategy_version!r}")

    @classmethod
    def from_entries(
        cls,
        entries: Mapping[str, ExitPolicySpec] | Iterable[tuple[str, ExitPolicySpec]],
        *,
        strategy_name: str | None = None,
        strategy_version: str | None = None,
    ) -> ExitPolicyResolver:
        """Mapping veya (setup, ExitPolicySpec) dizisinden degistirilemez cozumleyici olusturur."""
        return cls(
            specs=_normalize_entries(entries),
            strategy_name=strategy_name,
            strategy_version=strategy_version,
        )

    @classmethod
    def merge(
        cls,
        *sources: ExitPolicyResolver | Mapping[str, ExitPolicySpec] | Iterable[tuple[str, ExitPolicySpec]],
        strategy_name: str | None = None,
        strategy_version: str | None = None,
    ) -> ExitPolicyResolver:
        """Birden fazla kaynagi yinelenen/celisen anahtarlari sessizce ezmeden birlestirir."""
        combined: list[tuple[str, ExitPolicySpec]] = []
        for src in sources:
            if isinstance(src, ExitPolicyResolver):
                combined.extend(src.specs.items())
            elif isinstance(src, Mapping):
                combined.extend(src.items())
            else:
                combined.extend(src)
        return cls.from_entries(
            combined,
            strategy_name=strategy_name,
            strategy_version=strategy_version,
        )

    @classmethod
    def from_strategy(
        cls,
        strategy: object,
        *,
        require_complete: bool = True,
        _provider: object = _UNSET,
    ) -> ExitPolicyResolver:
        """Stratejinin deklaratif `default_exit_policies()` tanimindan cozumleyici kurar.

        - `default_exit_policies` metodu olmayan stratejilerde bos harita alinir (BOS gibi
          `setups=()` olan stratejiler gecerli kalir; kurulum bildiren ama politika
          bildirmeyen stratejiler `require_complete=True` iken gorunur hata uretir).
        - `Strategy.exit_policy()` protokolune dokunmaz.
        """
        info = getattr(strategy, "info", None)
        if info is None:
            raise ExitPolicyError("missing_strategy_info", "strateji nesnesinde `info` alani yok")
        name = getattr(info, "name", None)
        version = getattr(info, "version", None)
        declared_setups = tuple(getattr(info, "setups", ()))

        if _provider is _UNSET:
            _, provider = resolve_policy_provider(strategy, strategy_name=name)
        else:
            provider = _provider
        if provider is None:
            raw_policies: Mapping[str, ExitPolicySpec] | Iterable[tuple[str, ExitPolicySpec]] = ()
        elif callable(provider):
            try:
                provided = provider()
                if provided is None:
                    raw_policies = ()
                elif isinstance(provided, Mapping):
                    raw_policies = list(provided.items())
                elif isinstance(provided, (str, bytes)):
                    raw_policies = provided
                elif isinstance(provided, Iterable):
                    raw_policies = list(provided)
                else:
                    raw_policies = provided
            except ExitPolicyError:
                raise
            except Exception as exc:
                raise ExitPolicyError(
                    "policy_provider_error",
                    f"{name!r} stratejisinde default_exit_policies() cagrisi basarisiz: {type(exc).__name__}: {exc}",
                ) from exc
        else:
            raise ExitPolicyError(
                "invalid_policy_provider",
                f"{name!r} stratejisinde default_exit_policies cagrilabilir olmali",
            )

        resolver = cls.from_entries(
            raw_policies,
            strategy_name=name,
            strategy_version=version,
        )
        if require_complete:
            resolver.validate_coverage(declared_setups)
        return resolver

    @classmethod
    def from_legacy_entries(
        cls,
        legacy_registry: Mapping[str, tuple[str, int]],
        *,
        strategy_name: str | None = None,
        strategy_version: str | None = None,
        required_setups: Iterable[str] | None = None,
    ) -> ExitPolicyResolver:
        """Eski `default_exit_policies()` tanimlamayan stratejiler icin motor ornegine ozel
        dogrulanmis salt-okunur kopya olusturur. Global kayit sonradan degisse de bu ornek degismez.
        `trail` kipindeki eski kayitlarin kullanilmayan zaman stopu `None` olarak normalleştirilir.
        """
        if not isinstance(legacy_registry, Mapping):
            raise ExitPolicyError(
                "invalid_legacy_registry",
                f"eski cikis kaydi Mapping olmali, gelen: {type(legacy_registry).__name__}",
            )
        entries: list[tuple[str, ExitPolicySpec]] = []
        for raw_setup, raw_val in legacy_registry.items():
            setup = _validate_setup_name(raw_setup)
            if not isinstance(raw_val, tuple) or len(raw_val) != 2:
                raise ExitPolicyError(
                    "invalid_legacy_entry",
                    f"eski cikis kaydi (mode, time_stop) ikilisi olmali: {setup!r} -> {raw_val!r}",
                )
            mode, ts = raw_val
            ts_val = None if mode == "trail" else ts
            entries.append((setup, ExitPolicySpec(mode=mode, time_stop_bars=ts_val)))
        resolver = cls.from_entries(
            entries,
            strategy_name=strategy_name,
            strategy_version=strategy_version,
        )
        if required_setups is not None:
            resolver.validate_coverage(required_setups)
        return resolver

    @property
    def setups(self) -> tuple[str, ...]:
        return tuple(self.specs.keys())

    def __len__(self) -> int:
        return len(self.specs)

    def __contains__(self, setup: object) -> bool:
        return isinstance(setup, str) and setup in self.specs

    def has(self, setup: str | None) -> bool:
        """Kurulum bu cozumleyicide acikca tanimli mi?"""
        return isinstance(setup, str) and setup in self.specs

    def get(self, setup: str | None) -> ExitPolicySpec | None:
        """Tanimliysa `ExitPolicySpec`, tanimsizsa `None` dondurur."""
        if not isinstance(setup, str):
            return None
        return self.specs.get(setup)

    def require(self, setup: str | None) -> ExitPolicySpec:
        """Tanimliysa `ExitPolicySpec` dondurur; tanimsizsa gorunur `ExitPolicyError` firlatir."""
        spec = self.get(setup)
        if spec is None:
            raise ExitPolicyError(
                "missing_exit_policy",
                f"setup icin cikis politikasi tanimli degil: {setup!r} "
                f"(strateji={self.strategy_name!r}@{self.strategy_version!r})",
            )
        return spec

    def mode_of(self, setup: str | None) -> ExitMode | None:
        """Kurulumun cikis kipini ('target' | 'trail') ya da tanimsizsa `None` dondurur."""
        spec = self.get(setup)
        return None if spec is None else spec.mode

    def time_stop_of(self, setup: str | None) -> int | None:
        """Tanimli kurulumun zaman stopunu (pozitif int veya kapaliysa `None`) dondurur.

        Tanimsiz kurulumda `None` dondurmez; `ExitPolicyError('missing_exit_policy')` firlatir.
        Boylece tanimsiz setup ile zaman stopu kapali (`None`) tanimli setup karistirilmaz.
        """
        return self.require(setup).time_stop_bars

    def validate_coverage(self, required_setups: Iterable[str]) -> None:
        """Bildirilen tum kurulumlarin politikasinin eksiksiz tanimlandigini dogrular.

        Bos `required_setups` (orn. BOS stratejisi) gecerlidir.
        """
        req_list: list[str] = []
        seen: set[str] = set()
        for raw in required_setups:
            s = _validate_setup_name(raw)
            if s not in seen:
                seen.add(s)
                req_list.append(s)
        missing = [s for s in req_list if s not in self.specs]
        if missing:
            raise ExitPolicyError(
                "missing_setup_policies",
                f"eksik cikis politikasi tanimlari: {missing} "
                f"(strateji={self.strategy_name!r}@{self.strategy_version!r})",
            )
