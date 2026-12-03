"""Sinyal kaynagi (05 §3): MarketView'dan pencere cekip stratejiyi calistirir (eski adaptorun populate_indicators
karsiligi). Hata o cifte ozgudur; giris yok, cikislar etkilenmez."""
from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

import pandas as pd

from trader_core import ledger as L
from trader_core.signals import SignalParams

from . import arm_guard as AG
from .bars import (BARS_PER_DAY_4H, aggregate_4h_to_1d, tf_delta)
from .marketdata.sources import MarketView
from .position_manager import ExitContext
from .strategies.base import Strategy, StrategyContext, StrategyError, validate_row, validate_table
from .types import Position

log = logging.getLogger("engine.runner")
PENCERE_DELIK_KIPI = "say"          # Paket 2: pencere ici delik YALNIZ sayilir (sonuc degismez); kapiya cevirme ayri deploy + sahip onayi (config anahtari yok)
_OHLC = ["open", "high", "low", "close"]
_FILTERED_SKIPS = ("stop_width", "rr_below_min")   # gates._FILTERED_SKIPS ile ayni (kaydedilen elenmis adaylar)


@dataclass(frozen=True)
class SignalRow:
    pair: str
    bar_open_ts: datetime
    bar_close_ts: datetime
    signal: bool
    setup: str | None
    side: str | None
    skip_reason: str | None
    planned_entry: float
    planned_stop: float
    planned_target: float | None
    rr: float | None
    stop_dist_atr: float | None
    atr_tf: float | None
    atr_4h: float | None
    atr_ratio: float | None
    regime: str
    rh: float | None
    rl: float | None
    rh_touches: int
    rl_touches: int
    ema_value: float | None
    body_ratio: float | None
    wick_ratio: float | None
    edge_dist_atr: float | None
    pullback_ema: int
    reasons: str
    param_version_id: int
    arm_id: str | None = None              # DD-12 WP-11: bilesik strateji satiri `<kurulum>@<tf>`; tekli stratejide None
    tf: str | None = None                  # DD-12 WP-11: satirin tetik zaman dilimi; tekli stratejide None (bar suresinden bulunur)
    stop_dogal: float | None = None        # 27.11 stop tabani: kuralin degerlendirdigi DOGAL planli stop fiyati (None = kural uygulanmadi)
    stop_genisletildi: bool = False        # 27.11 stop tabani: planned_stop tabana genisletildi mi


@dataclass(frozen=True)
class SignalFrame:
    pair: str
    status: Literal["ok", "no_history", "data_gap", "error"]
    detail: str | None
    last: SignalRow | None
    table: pd.DataFrame | None
    trigger_bar: tuple[float, float, float] | None = None   # DD-12 WP-04: (high, low, volume) son kapanmis tetik bari; yoksa None
    extras: tuple["SignalFrame", ...] = ()                  # DD-12 WP-11: ayni adimda baska kurulumlarin adaylari (onceliksirali)


class SignalSource(Protocol):
    def frame(self, pair: str, D: datetime, params: SignalParams, version_id: int) -> SignalFrame: ...

    def exit_context(self, pair: str, pos: Position, D: datetime) -> ExitContext | None: ...


_WIDEN_MAX = 8        # seansli enstrumanda pencereyi en cok bu kadar katina genisletir (olu mum orani <= %87)
_WIDEN_MAX_1D = 3     # 1g yolu (4s'ten toplanir): dolu gun orani >= %33 varsayilir (hisse ~%71): en cok 3 x pencere gun okunur
_RETRY_MARGIN = 1.15  # tek yeniden okumada tahmine eklenen pay (daha eski gecmis biraz daha olu olabilir)
_LIVE_FRAC: dict[tuple[str, str], float] = {}     # (cift, tf) -> son gozlenen dolu bar orani; YALNIZ ilk okuma boyunu secer (sonuc degismez)


def _live_window(fetch, n: int, key: tuple[str, str], cap_mult: int = _WIDEN_MAX) -> pd.DataFrame:
    """Son `n` DOLU bari (+ aralarindaki olu mumlari) dondurur. `fetch(m) -> (tablo, bitti)` en cok `m` son birimi verir; `bitti` = depodaki gecmis
    tukendi (ham satir sayisina gore; 1g'de delikli gun atilsa da dogru). Okuma: ilk + tek yeniden okuma, gerekirse tavana kadar ucuncu
    okuma => sonuc yalniz (depo, D, n, tavan)'in fonksiyonu. Ilk okuma boyu: o cift/tf icin daha once gozlenen dolu orandan (`_LIVE_FRAC`; yoksa/kriptoda n); yeniden
    okuma boyu: gozlenen orandan (+pay). Sonuc ilk okuma boyuna BAGLI DEGIL (tail_active ayni son n dolu bari verir) => canli/geri test
    ayni. Gecmis yetmezse (depo bitti) ya da tavana (`cap_mult` x n) varildiysa n'den AZ dolu bar donebilir: bilincli, hata degil."""
    cap = n * cap_mult
    hint = _LIVE_FRAC.get(key, 1.0)
    m = n if hint >= 1.0 else min(cap, int(math.ceil(n / hint * 1.1)) + 32)
    df, ex = fetch(m)
    keep = AG.active_mask(df)
    if keep is None:
        if len(df):
            _LIVE_FRAC[key] = 1.0
        return df.iloc[-n:]
    got = int(keep.sum())
    if len(df):
        _LIVE_FRAC[key] = max(got, 1) / len(df)
    if got >= n or ex or m >= cap:                          # yeterli / magazadaki tum gecmis okundu / tavan
        return AG.tail_active(df, n)
    m2 = min(cap, int(math.ceil(n * len(df) / max(got, 1) * _RETRY_MARGIN)) + 32)
    if m2 > m:
        df, ex = fetch(m2)
        keep = AG.active_mask(df)
        if keep is not None and int(keep.sum()) < n and not ex and m2 < cap:
            df, _ = fetch(cap)                  # eski gecmis daha olu: tavana kadar oku (sonuc okuma gecmisine/ipucuna BAGLI OLMASIN)
    return AG.tail_active(df, n)


def _bars_window(view: MarketView, pair: str, tf: str, D: datetime, n: int) -> pd.DataFrame:
    """`view.bars(n)` ile ayni, ama pencere n DOLU bar sayar: olu mum (hacim 0, o=h=l=c) olan seansli enstrumanda pencereyi genisletip
    son n dolu bari (+ aralarindaki olu mumlari) dondurur. Olu mum yoksa tam olarak `view.bars(pair, tf, D, n)` (kripto: degismez). Boylece
    EMA/ATR tohum etkisi 7/24 enstrumanla ayni mertebede kalir ve canli pencere kesiti tum gecmis (geri test) hesabiyla ayni degeri verir."""
    def fetch(m: int):
        df = view.bars(pair, tf, D, m)
        return df, len(df) < m
    return _live_window(fetch, n, (pair, tf))


def _bars_1d(view: MarketView, pair: str, D: datetime, n: int) -> pd.DataFrame:
    """Son `n` DOLU 1g bar: 4s barlardan (UTC gunu = 6 x 4s) toplanir; 1g penceresi 4s penceresinden (WINDOW_ARM['4h']) BAGIMSIZ ve daha
    uzundur (EMA(50) tohum etkisi <= 1e-9 icin ~600 gun): 4s okumasi yalniz bu yolda buyur. Depoda daha az gecmis varsa var olan kullanilir."""
    def fetch(m: int):
        k = BARS_PER_DAY_4H * m + BARS_PER_DAY_4H - 1                  # +5: bas kismi gun atilsa da m tam gun
        h4 = view.bars(pair, "4h", D, k)
        return aggregate_4h_to_1d(h4), len(h4) < k
    return _live_window(fetch, n, (pair, "1d"), _WIDEN_MAX_1D)


def _opt(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _int0(x) -> int:
    v = _opt(x)
    return int(v) if v is not None else 0


def _text(x, default: str | None = None) -> str | None:
    return x if isinstance(x, str) else default


def _to_row(pair: str, open_ts: datetime, close_ts: datetime, r: pd.Series, version_id: int, trig=None, tf=None) -> SignalRow:
    pe, ps = _opt(r["planned_entry"]), _opt(r["planned_stop"])
    return SignalRow(
        pair=pair, bar_open_ts=open_ts, bar_close_ts=close_ts, signal=bool(r["signal"]),
        setup=_text(r["setup"]), side=_text(r["side"]), skip_reason=_text(r["skip_reason"]),
        planned_entry=pe if pe is not None else float("nan"), planned_stop=ps if ps is not None else float("nan"),
        planned_target=_opt(r["planned_target"]), rr=_opt(r["rr"]), stop_dist_atr=_opt(r["stop_dist_atr"]),
        atr_tf=_opt(r["atr_tf"]), atr_4h=_opt(r["atr_4h"]), atr_ratio=_opt(r["atr_ratio"]),
        regime=_text(r["regime"], "unclear"), rh=_opt(r["rh"]), rl=_opt(r["rl"]),
        rh_touches=_int0(r["rh_touches"]), rl_touches=_int0(r["rl_touches"]), ema_value=_opt(r["ema_value"]),
        body_ratio=_opt(r["body_ratio"]), wick_ratio=_opt(r["wick_ratio"]), edge_dist_atr=_opt(r["edge_dist_atr"]),
        pullback_ema=_int0(r["pullback_ema"]), reasons=_text(r["reasons"], "") or "", param_version_id=int(version_id))


def _params_map(params) -> Mapping[str, object]:
    if isinstance(params, SignalParams):
        return {k: getattr(params, k) for k in L.PARAM_KEYS}
    return params


class WindowedSignalSource:
    """Paper/canli: her karar adiminda pencere cek, stratejiyi calistir."""

    def __init__(self, view: MarketView, strategy: Strategy, *, strict: bool = False,
                 last_exit_fn: Callable[[str, datetime], tuple[datetime, str] | None] | None = None,
                 pairs: Sequence[str] | None = None) -> None:
        self.view = view
        self.strategy = strategy
        self.strict = strict
        self.last_exit_fn = last_exit_fn
        self.counters: Counter = Counter()
        self._delik_tf: dict[str, int] = {}               # bu karar turunda tf -> pencere ici eksik adim (gozlem)
        self._cache: dict[tuple[str, datetime, int], SignalFrame] = {}
        self._latest: dict[tuple[str, datetime], SignalFrame] = {}
        self._cache_d: datetime | None = None
        self.pairs = list(pairs) if pairs is not None else []        # taranacak ciftler (biliniyorsa 1g tur ozeti tur biter bitmez yazilir)

    def _new_step(self, D: datetime) -> None:
        return None

    # ------------------------------------------------------------------ frame
    def frame(self, pair: str, D: datetime, params, version_id: int) -> SignalFrame:
        if self._cache_d != D:
            self._cache.clear()
            self._latest.clear()
            self._cache_d = D
            self._new_step(D)
        key = (pair, D, int(version_id))
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        fr = self._build(pair, D, _params_map(params), int(version_id))
        self._cache[key] = fr
        self._latest[(pair, D)] = fr
        return fr

    def _bad(self, pair: str, status: str, detail: str, *, error: bool = False) -> SignalFrame:
        self.counters["errors" if error else status] += 1
        log.log(logging.CRITICAL if error else logging.WARNING, "sinyal karesi %s: %s (%s)", pair, status, detail)
        return SignalFrame(pair=pair, status=status, detail=detail, last=None, table=None)  # type: ignore[arg-type]

    def _gather(self, pair: str, D: datetime, params: Mapping[str, object]):
        """Yan etkisiz pencere toplama -> (bars, trig, None) ya da (None, None, (durum, ayrinti))."""
        info = self.strategy.info
        tf = str(params["trigger_tf"])
        if tf not in info.allowed_trigger_tfs:
            raise StrategyError("bad_table", f"trigger_tf izinli degil: {tf}")
        names = {("trigger" if t == "trigger" else t): (tf if t == "trigger" else t) for t in info.timeframes}
        bars: dict[str, pd.DataFrame] = {}
        for key, real in names.items():
            bars[real] = _bars_window(self.view, pair, real, D, info.window_bars[real])
        trig = bars[tf]
        for key, real in names.items():
            if len(bars[real]) < info.warmup_bars[real]:
                return None, None, ("no_history", f"{real}:{len(bars[real])}<{info.warmup_bars[real]}")
        if len(trig) == 0 or trig.index[-1].to_pydatetime() != D - tf_delta(tf):
            return None, None, ("data_gap", "trigger_bar_missing")
        for key, real in names.items():
            need = info.min_contiguous.get(key)
            if need is not None and self.view.contiguous_tail(pair, real, D) < need:
                return None, None, ("data_gap", "hole")
        return bars, trig, None

    def _build(self, pair: str, D: datetime, params: Mapping[str, object], version_id: int) -> SignalFrame:
        info = self.strategy.info
        try:
            tf = str(params["trigger_tf"])
            if tf not in info.allowed_trigger_tfs:
                raise StrategyError("bad_table", f"trigger_tf izinli degil: {tf}")
            bars, trig, bad = self._gather(pair, D, params)
            if bad is not None:
                return self._bad(pair, bad[0], bad[1])
            ctx = StrategyContext(pair=pair, D=D, tf=tf, params=params, bars=bars, last_exit=None)
            sig = self.strategy.compute(ctx)
            validate_table(sig, info, trig.index)
            last_exit = self.last_exit_fn(pair, D) if self.last_exit_fn is not None else None
            fctx = StrategyContext(pair=pair, D=D, tf=tf, params=params, bars=bars, last_exit=last_exit)
            last_row = self.strategy.post_filter(sig.iloc[-1], fctx)
            validate_row(last_row, info)
            if bool(last_row["signal"]) and not bool(sig.iloc[-1]["signal"]):
                raise StrategyError("bad_table", "post_filter aday ekleyemez")
            if bool(last_row["signal"]):
                for k in ("planned_entry", "planned_stop", "planned_target", "setup", "side"):
                    a, b = last_row[k], sig.iloc[-1][k]
                    same = (a == b) or (isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b))
                    if not same:
                        raise StrategyError("bad_table", f"post_filter {k} degistiremez")
            table = sig.join(trig[_OHLC])
            for c in ("signal", "skip_reason", "reasons"):
                table.iloc[-1, table.columns.get_loc(c)] = last_row[c]
            open_ts = trig.index[-1].to_pydatetime()
            row = _to_row(pair, open_ts, D, table.iloc[-1], version_id, trig, tf)
            tb = None
            if "volume" in trig.columns:
                lt = trig.iloc[-1]
                tb = (float(lt["high"]), float(lt["low"]), float(lt["volume"]))
            return SignalFrame(pair=pair, status="ok", detail=None, last=row, table=table, trigger_bar=tb)
        except Exception as e:  # noqa: BLE001
            if self.strict:
                raise
            self.counters["callback_errors"] += 1
            return self._bad(pair, "error", f"{type(e).__name__}: {e}", error=True)

    # ------------------------------------------------------------------ exit_context
    def exit_context(self, pair: str, pos: Position, D: datetime) -> ExitContext | None:
        fr = self._latest.get((pair, D))
        if fr is None or fr.status != "ok" or fr.table is None or pos.entry_bar_open is None:
            return None
        t = fr.table
        sl = t[t.index >= pd.Timestamp(pos.entry_bar_open)]
        return ExitContext(bar_close_ts=D, highs=sl["high"].to_numpy(dtype=float), lows=sl["low"].to_numpy(dtype=float),
                           atrs=sl["atr_tf"].to_numpy(dtype=float), regime_last=_text(t["regime"].iloc[-1]),
                           last_close=float(t["close"].iloc[-1]), n_closed=len(sl))
