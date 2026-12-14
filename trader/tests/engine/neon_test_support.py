"""Neon V1 motor entegrasyonu regresyon testleri icin ortak salt-test yardimcilari.

Yalnizca gecici dizinlerde sentetik OHLCV/market.sqlite ve izole paper config uretir.
Hicbir uretim kodu veya global exit kaydi degistirmez.

R10 Notu:
- Aktif test penceresinde (active_start..active_end cevresi, 4h kova sinirlarina hizali)
  once deterministik 1m OHLCV yolu uretilir; 15m, 1h ve 4h barlari bu 1m serisinden
  yeniden orneklenerek (resample) turetilir.
- Mark fiyat 1m serisi, last 1m serisi ile ayni OHLC fiyatlariyla (volume=0.0) uretilir.
- Eski isinma donemi (aktif pencere oncesi) performans amaciyla 1h ve 4h olarak saklanir.
- Eksik 1h bar testi (omit_1h_opens) veriler uretildikten sonra yalnizca 1h tablosundan
  ilgili bari cikarir; 1m ve 15m serilerine dokunmaz.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

from trader_core import ledger as L
from trader_core import signals as S
from trader_engine.bars import to_ms
from trader_engine.config import EngineConfig, load_cli_config
from trader_engine.exchange.rules import extract_all_rules, spec_to_json
from trader_engine.marketdata.store import MarketStore
from trader_engine.types import Bar, FundingPoint

TRADER_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = TRADER_ROOT / "config"
EXCHANGE_INFO_FIXTURE = Path(__file__).parent / "fixtures" / "binance" / "exchange_info_sample.json"

NEON_SETUPS: tuple[str, ...] = ("BEAR_TRAP", "ATR_ASYM_REV", "TREND_BAR_BRK", "DARVAS_BRK")


def default_signal_params_dict() -> dict[str, Any]:
    """Ledger PARAM_KEYS ile tam uyumlu varsayilan strateji parametre sozlugu."""
    return {k: getattr(S.DEFAULT_SIGNAL_PARAMS, k) for k in L.PARAM_KEYS}


def write_synthetic_rules(store: MarketStore, pairs: Sequence[str], now: datetime) -> None:
    """Gecici market.sqlite icine borsa sembol kurallarini yazar (ag erisimi yok)."""
    info = json.loads(EXCHANGE_INFO_FIXTURE.read_text(encoding="utf-8"))
    by_sym = {s["symbol"]: s for s in info["symbols"]}
    template = by_sym["BTCUSDT"]
    symbols_needed: list[str] = []
    for p in pairs:
        sym = p.replace("/", "")
        symbols_needed.append(sym)
        if sym not in by_sym:
            cloned = copy.deepcopy(template)
            cloned["symbol"] = sym
            cloned["baseAsset"] = p.split("/")[0]
            info["symbols"].append(cloned)
            by_sym[sym] = cloned
    extracted = extract_all_rules(info, symbols_needed)
    now_ms = to_ms(now)
    for p in pairs:
        sym = p.replace("/", "")
        store.put_rules(p, spec_to_json(extracted[sym]), now_ms)


def make_1h_series(
    end_dt: datetime,
    n_bars: int,
    *,
    base_price: float = 10000.0,
    drift_per_bar: float = 0.4,
    bar_range: float = 20.0,
    volume: float = 100.0,
) -> pd.DataFrame:
    """Deterministik, 1h hizali, kapanis <= end_dt olan sentetik OHLCV DataFrame uretir."""
    start_open = end_dt - timedelta(hours=n_bars)
    idx = pd.date_range(start=start_open, periods=n_bars, freq="1h", tz=timezone.utc)
    i = np.arange(n_bars, dtype=float)
    wave = np.sin(i * 0.35) * (bar_range * 0.25)
    opens = base_price + i * drift_per_bar + wave
    closes = opens + drift_per_bar * 0.8 + np.cos(i * 0.5) * (bar_range * 0.15)
    highs = np.maximum(opens, closes) + bar_range * 0.45
    lows = np.minimum(opens, closes) - bar_range * 0.45
    vols = np.full(n_bars, float(volume), dtype=float)
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": vols},
        index=idx,
    )


def inject_trend_bar_brk_signal(df_1h: pd.DataFrame, signal_open_ts: datetime) -> pd.DataFrame:
    """Belirtilen 1h barinda deterministik TREND_BAR_BRK (long) sinyali olusturur."""
    df = df_1h.copy()
    pos = df.index.get_loc(pd.Timestamp(signal_open_ts))
    assert isinstance(pos, int) and pos >= 30, "Sinyal bari icin yeterli gecmis olmali"

    base = float(df["close"].iloc[pos - 3])
    # pos-5: box_hi yuksek tutularak DARVAS_BRK cakismasi onlenir
    df.iloc[pos - 5, df.columns.get_loc("high")] = base + 120.0
    # pos-2: yuksek tavan
    df.iloc[pos - 2, df.columns.get_loc("open")] = base
    df.iloc[pos - 2, df.columns.get_loc("high")] = base + 35.0
    df.iloc[pos - 2, df.columns.get_loc("low")] = base - 10.0
    df.iloc[pos - 2, df.columns.get_loc("close")] = base + 10.0
    # pos-1: c[pos-1] <= h[pos-2]
    df.iloc[pos - 1, df.columns.get_loc("open")] = base + 10.0
    df.iloc[pos - 1, df.columns.get_loc("high")] = base + 20.0
    df.iloc[pos - 1, df.columns.get_loc("low")] = base - 5.0
    df.iloc[pos - 1, df.columns.get_loc("close")] = base + 12.0
    # pos: c[pos] > h[pos-1] ile temiz yukari kirilim (TREND_BAR_BRK long)
    df.iloc[pos, df.columns.get_loc("open")] = base + 12.0
    df.iloc[pos, df.columns.get_loc("high")] = base + 32.0
    df.iloc[pos, df.columns.get_loc("low")] = base + 5.0
    df.iloc[pos, df.columns.get_loc("close")] = base + 28.0
    return df


def resample_ohlcv(df: pd.DataFrame, freq: str, expected_count: int) -> pd.DataFrame:
    """Alt zaman diliminden tam kovalar icin OHLCV yeniden orneklemesi yapar."""
    counts = df["close"].resample(freq, label="left", closed="left").count()
    agg = df.resample(freq, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    return agg.loc[counts == expected_count].dropna()


def resample_4h_from_1h(df_1h: pd.DataFrame) -> pd.DataFrame:
    """1h serisinden tam kapanmis 4h barlari uretir (yalniz 4 adet 1h iceren kovalar)."""
    return resample_ohlcv(df_1h, "4h", 4)


def _floor_4h(dt: datetime) -> datetime:
    return dt.replace(hour=(dt.hour // 4) * 4, minute=0, second=0, microsecond=0)


def _ceil_4h(dt: datetime) -> datetime:
    f = _floor_4h(dt)
    return f if f == dt else f + timedelta(hours=4)


def synthesize_consistent_1m_from_1h(df_1h_slice: pd.DataFrame) -> pd.DataFrame:
    """Verilen 1h diliminden her saatlik barin (O, H, L, C, V) degerlerini birebir koruyan 1m OHLCV uretir.

    Her 60 dakikalik kova icin:
      - dakika 0 acilisi == 1h open
      - dakika 15 zirvesi == 1h high
      - dakika 45 dibi == 1h low
      - dakika 59 kapanisi == 1h close
      - tum 1m barlar [1h low, 1h high] araliginda ve low <= min(o,c) <= max(o,c) <= high
      - 60 dakikanin hacim toplami == 1h volume
    """
    timestamps: list[pd.Timestamp] = []
    opens: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []
    vols: list[float] = []

    # 61 dugumlu parcali dogrusal yol: 0 -> 15 (H) -> 45 (L) -> 60 (C)
    # (low == high ise sabit yol)
    for ts, row in df_1h_slice.iterrows():
        o = float(row["open"])
        h = float(row["high"])
        l = float(row["low"])
        c = float(row["close"])
        v = float(row["volume"])
        assert l <= min(o, c) and max(o, c) <= h and v >= 0.0, (
            f"Gecersiz kaynak 1h OHLCV @ {ts}: O={o} H={h} L={l} C={c} V={v}"
        )

        # 61 nokta: k=0..60
        pts = np.empty(61, dtype=float)
        pts[0:16] = np.linspace(o, h, 16)
        pts[15:46] = np.linspace(h, l, 31)
        pts[45:61] = np.linspace(l, c, 16)
        pts[0] = o
        pts[15] = h
        pts[45] = l
        pts[60] = c

        v_per_min = v / 60.0
        base_dt = ts.to_pydatetime()
        for m in range(60):
            mo = float(pts[m])
            mc = float(pts[m + 1])
            mh = max(mo, mc)
            ml = min(mo, mc)
            if m == 15:
                mh = h
            if m == 45:
                ml = l
            timestamps.append(pd.Timestamp(base_dt + timedelta(minutes=m)))
            opens.append(mo)
            highs.append(mh)
            lows.append(ml)
            closes.append(mc)
            vols.append(v_per_min)

    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": vols},
        index=pd.DatetimeIndex(timestamps, tz=timezone.utc),
    )


def populate_market_store(
    db_path: Path,
    pairs: Sequence[str],
    df_1h_by_pair: dict[str, pd.DataFrame],
    *,
    active_start: datetime,
    active_end: datetime,
    now: datetime,
    omit_1h_opens: dict[str, Iterable[datetime]] | None = None,
    funding_points: Sequence[FundingPoint] | None = None,
) -> None:
    """Gecici market.sqlite dosyasina tutarli 1m/15m/1h/4h (ve istege bagli funding) verisi yazar.

    Aktif aralikta (4h sinirlarina hizali) once 1m OHLCV uretilir; 15m, 1h ve 4h barlari
    bu 1m serisinden resample edilerek birebir tutarli bicimde olusturulur.
    `omit_1h_opens` yalnizca 1h barlarini eksiltir; 1m ve 15m serilerine dokunmaz.
    """
    store = MarketStore(db_path)
    try:
        write_synthetic_rules(store, pairs, now)
        now_ms = to_ms(now)
        omit_map = {p: {pd.Timestamp(t) for t in ts_list} for p, ts_list in (omit_1h_opens or {}).items()}

        win_start = _floor_4h(active_start - timedelta(hours=1))
        win_end = _ceil_4h(active_end)

        for pair in pairs:
            df_1h_src = df_1h_by_pair[pair]
            omitted = omit_map.get(pair, set())
            bars_to_put: list[Bar] = []

            # Aktif pencere: 1m'den 15m, 1h, 4h resample
            active_1h_slice = df_1h_src.loc[
                (df_1h_src.index >= pd.Timestamp(win_start)) & (df_1h_src.index < pd.Timestamp(win_end))
            ]
            df_1m_active = synthesize_consistent_1m_from_1h(active_1h_slice)
            df_15m_active = resample_ohlcv(df_1m_active, "15min", 15)
            df_1h_active = resample_ohlcv(df_1m_active, "1h", 60)
            df_4h_active = resample_ohlcv(df_1m_active, "4h", 240)

            # Isinma + aktif 1h birlesimi (aktif pencere 1m'den turetilmis degerleri kullanir)
            df_1h_full = df_1h_src.copy()
            df_1h_full.loc[df_1h_active.index, ["open", "high", "low", "close", "volume"]] = df_1h_active

            # Isinma + aktif 4h birlesimi
            df_4h_full = resample_4h_from_1h(df_1h_full)
            if not df_4h_active.empty:
                df_4h_full.loc[df_4h_active.index, ["open", "high", "low", "close", "volume"]] = df_4h_active

            for ts, row in df_1h_full.iterrows():
                if ts in omitted:
                    continue
                bars_to_put.append(
                    Bar(pair, "last", "1h", ts.to_pydatetime(),
                        float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]), float(row["volume"]))
                )

            for ts, row in df_4h_full.iterrows():
                bars_to_put.append(
                    Bar(pair, "last", "4h", ts.to_pydatetime(),
                        float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]), float(row["volume"]))
                )

            for ts, row in df_15m_active.iterrows():
                bars_to_put.append(
                    Bar(pair, "last", "15m", ts.to_pydatetime(),
                        float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]), float(row["volume"]))
                )

            for ts, row in df_1m_active.iterrows():
                dt = ts.to_pydatetime()
                o, h, l, c, v = float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]), float(row["volume"])
                bars_to_put.append(Bar(pair, "last", "1m", dt, o, h, l, c, v))
                bars_to_put.append(Bar(pair, "mark", "1m", dt, o, h, l, c, 0.0))

            store.put_bars(bars_to_put, now_ms=now_ms)

        if funding_points:
            store.put_funding(list(funding_points))
    finally:
        store.close()


def verify_ohlcv_timeframe_consistency(
    db_path: Path,
    pair: str,
    start_dt: datetime,
    end_dt: datetime,
    *,
    tol: float = 1e-9,
) -> dict[str, int]:
    """Aktif aralikta 1m -> 15m/1h/4h OHLCV toplama esitliklerini ve satir ici fiyat iliskilerini dogrular."""
    store = MarketStore(db_path)
    try:
        e_ms = to_ms(end_dt)
        def _slice(tf: str) -> list[Bar]:
            return [b for b in store.query_bars("last", pair, tf, e_ms, None) if start_dt <= b.open_ts < end_dt]

        b1m = _slice("1m")
        b15m = _slice("15m")
        b1h = _slice("1h")
        b4h = _slice("4h")
    finally:
        store.close()

    def _to_df(bars: Sequence[Bar]) -> pd.DataFrame:
        rows = [
            {
                "ts": pd.Timestamp(b.open_ts),
                "open": float(b.o),
                "high": float(b.h),
                "low": float(b.l),
                "close": float(b.c),
                "volume": float(b.v),
            }
            for b in bars
        ]
        df = pd.DataFrame(rows).set_index("ts").sort_index()
        for ts, r in df.iterrows():
            assert all(math.isfinite(r[c]) for c in ("open", "high", "low", "close", "volume"))
            assert r["open"] > 0 and r["high"] > 0 and r["low"] > 0 and r["close"] > 0
            assert r["low"] <= min(r["open"], r["close"]) + tol, f"low > min(O,C) @ {ts}"
            assert r["high"] + tol >= max(r["open"], r["close"]), f"high < max(O,C) @ {ts}"
            assert r["volume"] >= 0.0
        return df

    df1m = _to_df(b1m)
    checked: dict[str, int] = {"1m": len(df1m)}
    for label, bars, freq, expected_n in (
        ("15m", b15m, "15min", 15),
        ("1h", b1h, "1h", 60),
        ("4h", b4h, "4h", 240),
    ):
        df_tf = _to_df(bars)
        ref = resample_ohlcv(df1m, freq, expected_n)
        common = df_tf.index.intersection(ref.index)
        assert len(common) > 0, f"{pair} {label} icin karsilastirilacak tam kova yok"
        for ts in common:
            for col in ("open", "high", "low", "close", "volume"):
                got = float(df_tf.loc[ts, col])
                exp = float(ref.loc[ts, col])
                assert abs(got - exp) <= tol * max(1.0, abs(exp)), (
                    f"{pair} {label} @ {ts} {col} uyusmazligi: got={got}, expected_from_1m={exp}"
                )
        checked[label] = len(common)
    return checked


def load_isolated_paper_config(
    tmp_path: Path,
    *,
    market_db: Path | None = None,
    ml1_override: dict[str, Any] | None = None,
    exit_modes_override: dict[str, Any] | None = None,
    isolate_ml_paths: bool = True,
) -> EngineConfig:
    """Gercek load_cli_config(bot='learner', env='paper') yolunu yukler; yalniz gecici dosya yollarini izole eder."""
    cfg = load_cli_config(CONFIG_DIR, bot="learner", env="paper")
    ml1_cfg = copy.deepcopy(ml1_override if ml1_override is not None else cfg.ml1)
    if isolate_ml_paths and isinstance(ml1_cfg, dict):
        ml1_cfg.setdefault("paket_yolu", str(tmp_path / "ml_runtime" / "ml1" / "ml1_package.json"))

    updates: dict[str, Any] = {
        "var_dir": str(tmp_path / "var"),
        "market_db": str(market_db or (tmp_path / "market.sqlite")),
        "history_dir": str(tmp_path / "hist"),
        "kill_file": str(tmp_path / "KILL"),
        "pause_file": str(tmp_path / "PAUSE"),
        "startup_wait_s": 0.0,
        "ml1": ml1_cfg,
    }
    if exit_modes_override is not None:
        updates["exit_modes"] = copy.deepcopy(exit_modes_override)
    return dataclasses.replace(cfg, **updates)


def init_fresh_neon_ledger(cfg: EngineConfig) -> int:
    """Uretimdeki `init-ledger` yolunu yansitarak taze ledger'da varsayilan Neon parametrelerini aktive eder."""
    Path(cfg.ledger_path).parent.mkdir(parents=True, exist_ok=True)
    led = L.open_ledger(cfg.ledger_path, cfg.bot, create=True, migrate=False)
    try:
        return led.init_params(default_signal_params_dict(), reason="strategy:neon_v1@1.0 init")
    finally:
        led.close()
